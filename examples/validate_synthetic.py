"""End-to-end synthetic validation of fetcheck (figures + CSV snapshots).

ALL DATA ARE SYNTHETIC, from fetcheck.synth (a GCA device whose mu(VG) and
RC(VG) are known by construction) - NOT experimental data. The pass/fail
checks themselves live in fetcheck.selfcheck (also run by `fetcheck check`
and tests/test_core.py); this script adds the figure and CSV snapshots.

Rerun:  python validate_synthetic.py
Outputs (written next to this script under output/):
  synthetic_transfer.csv, synthetic_output_sweeps.csv,
  validation_summary.csv, fig_synthetic_validation.png/.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import mobility, reliability, contact, diagnostics  # noqa: E402
from fetcheck import synth  # noqa: E402
from fetcheck.selfcheck import run_checks  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)

CI, VTH = synth.CI, synth.VTH
VDS_LIST = (-0.5, -3.0, -18.0)
VG = np.arange(110.0, -41.0, -2.0)

# --------------------------------------------------------------------------
# Data for figures and snapshots
# --------------------------------------------------------------------------
ids4, vp1, vp2, ov = synth.transfer_4pp(VG, -3.0)
v4p = vp1 - vp2
_, mu_hof = mobility.hofstein_4pp(VG, ids4, vp1, vp2, VTH, synth.D4P, synth.W4, CI)
_, mu_4pp_der = mobility.derivative_4pp(VG, ids4, v4p, synth.D4P, synth.W4, CI)

mu_2p, ids2_map = {}, {}
for vds in VDS_LIST:
    ids2, _ = synth.transfer_2p(VG, vds)
    ids2_map[vds] = ids2
    _, mu_2p[vds] = mobility.derivative_linear(VG, ids2, vds,
                                               synth.L2, synth.W2, CI)

VG_S = np.arange(10.0, -41.0, -2.0)
ids_sat, ov_s = synth.saturation_2p(VG_S, -60.0)
_, mu_sat = mobility.derivative_saturation(VG_S, ids_sat, synth.L2, synth.W2, CI)

vds_sweep = np.linspace(0.0, -3.0, 31)
rc_ext, rs_ext, vg_out, out_rows = [], [], [], []
for vg_fix in (0.0, -20.0, -40.0):
    ids_o, vp1_o, vp2_o = synth.output_sweep_4pp(vg_fix, vds_sweep)
    res = contact.extract_resistances(vds_sweep, ids_o, vp1_o - vp2_o,
                                      synth.L4, synth.D4P)
    rc_ext.append(res["rc"] * synth.W4)
    rs_ext.append(res["rs"] * synth.W4)
    vg_out.append(vg_fix)
    out_rows.append(np.column_stack([np.full_like(vds_sweep, vg_fix),
                                     vds_sweep, ids_o, vp1_o, vp2_o]))
rc_ext, rs_ext = np.array(rc_ext), np.array(rs_ext)

with np.errstate(divide="ignore", invalid="ignore"):
    g4 = np.where(np.abs(v4p) > 0, np.abs(ids4 / v4p), 0.0)
fit4 = mobility.fit_linear_regime(VG, g4, 1.0, synth.D4P, synth.W4, CI, (-40.0, 80.0))
r4pp = reliability.reliability_factor(VG, g4, fit4["slope"], (-40.0, 80.0))
ids2_m3 = ids2_map[-3.0]
with np.errstate(divide="ignore", invalid="ignore"):
    g2 = np.where(np.abs(ids2_m3) > 0, np.abs(ids2_m3 / -3.0), 0.0)
fit2 = mobility.fit_linear_regime(VG, g2, 1.0, synth.L2, synth.W2, CI, (-40.0, 60.0))
r2p = reliability.reliability_factor(VG, g2, fit2["slope"], (-40.0, 60.0))

# diagnostics demo on the synthetic 2P record
i_on = int(np.argmin(np.abs(VG + 40.0)))
checks = [
    diagnostics.r1_reliability_factor(r2p),
    diagnostics.r2_lin_sat_consistency(fit2["mu"], float(np.nanmax(mu_sat))),
    diagnostics.r3_vds_dependence([5, 30, 180], [mu_2p[v][i_on] for v in VDS_LIST]),
    diagnostics.r4_geometry_risk(synth.L2, synth.W2, fit2["mu"]),
    diagnostics.r5_mobility_hump(VG, mu_2p[-3.0], VTH),
    diagnostics.r6_reporting_completeness(
        dict(L=synth.L2, W=synth.W2, Ci=CI, vds=-3.0, scan_rate=None,
             temperature=295, hysteresis_direction=None, regime="linear")),
]
verdict = diagnostics.summarise(checks)

# --------------------------------------------------------------------------
# Self-check battery (single source: fetcheck.selfcheck)
# --------------------------------------------------------------------------
results = run_checks()
print("=== fetcheck synthetic validation (SYNTHETIC DATA, not experimental) ===")
for r in results[:-1]:
    print(f"[{'PASS' if r['passed'] else 'FAIL'}] {r['name']}: "
          f"{r['value']:.4g} (criterion {r['criterion']})")
print(f"reliability factor: 2P r={r2p:.3f}, 4PP r={r4pp:.3f}")
print(f"2P diagnostics verdict: {verdict['verdict']} "
      f"({verdict['n_fail']} fail, {verdict['n_warn']} warn)")
for c in verdict["checks"]:
    print(f"  {c['id']}: {c['flag']} - {c['detail']}")

# --------------------------------------------------------------------------
# CSV snapshots
# --------------------------------------------------------------------------
header = ("vg_V,vds_V,ids_2p_A,ids_4pp_A,vp1_V,vp2_V,mu_true,mu_2p_deriv,"
          "mu_4pp_deriv,mu_4pp_hofstein")
table = np.column_stack([VG, np.full_like(VG, -3.0), ids2_m3, ids4, vp1, vp2,
                         synth.mu_true(ov), mu_2p[-3.0], mu_4pp_der, mu_hof])
np.savetxt(OUT / "synthetic_transfer.csv", table, delimiter=",", header=header,
           comments="")
np.savetxt(OUT / "synthetic_output_sweeps.csv", np.vstack(out_rows),
           delimiter=",", header="vg_V,vds_V,ids_A,vp1_V,vp2_V", comments="")
with open(OUT / "validation_summary.csv", "w", encoding="utf-8") as fh:
    fh.write("check,value,criterion,pass\n")
    for r in results[:-1]:
        fh.write(f"{r['name']},{r['value']:.4g},{r['criterion']},"
                 f"{'PASS' if r['passed'] else 'FAIL'}\n")
    fh.write(f"reliability_factor_2p,{r2p:.3f},info,\n")
    fh.write(f"reliability_factor_4pp,{r4pp:.3f},info,\n")
    fh.write(f"diagnostics_verdict,{verdict['verdict']},info,\n")

# --------------------------------------------------------------------------
# Figure
# --------------------------------------------------------------------------
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

fig, ax = plt.subplots(2, 2, figsize=(10, 7.5))
fig.suptitle("fetcheck validation on SYNTHETIC GCA device "
             "(RC(VG) and mu(VG) known by construction)", fontsize=11)

a = ax[0, 0]
for vds in VDS_LIST:
    a.semilogy(VG, np.abs(ids2_map[vds]) + 1e-15, label=f"2P, $V_{{DS}}$={vds} V")
a.semilogy(VG, np.abs(ids4) + 1e-15, "k--", label="4PP, $V_{DS}$=-3 V")
a.set_xlabel("$V_G$ (V)"); a.set_ylabel("$|I_{DS}|$ (A)")
a.set_title("(a) transfer characteristics"); a.legend(fontsize=8)

a = ax[0, 1]
a.plot(VG, synth.mu_true(ov), "k-", lw=2, label="true $\\mu(V_G)$ (input)")
for vds in VDS_LIST:
    a.plot(VG, mu_2p[vds], alpha=0.7, label=f"2P deriv, {vds} V")
a.plot(VG, mu_4pp_der, "g--", label="4PP deriv (Eq. 6)")
a.plot(VG, mu_hof, "ro", ms=4, label="4PP Hofstein (Eq. 8)")
a.set_xlabel("$V_G$ (V)"); a.set_ylabel("$\\mu$ (cm$^2$V$^{-1}$s$^{-1}$)")
a.set_ylim(0, 12); a.set_title("(b) linear-regime mobility")
a.legend(fontsize=7, loc="upper right")

a = ax[1, 0]
ov_grid = np.linspace(20, 120, 200)
a.semilogy(ov_grid, synth.rc_w_true(ov_grid), "r-", label="$R_C\\cdot W$ (input)")
a.semilogy(ov_grid, synth.L4 / synth.sheet_conductance(ov_grid),
           "b-", label="$R_S\\cdot W$ (input, 4PP geom.)")
a.semilogy(VTH - np.array(vg_out), rc_ext, "rs", mfc="none",
           label="$R_C\\cdot W$ (extracted)")
a.semilogy(VTH - np.array(vg_out), rs_ext, "bo", mfc="none",
           label="$R_S\\cdot W$ (extracted)")
a.set_xlabel("overdrive $|V_G-V_{th}|$ (V)"); a.set_ylabel("$R\\cdot W$ ($\\Omega\\cdot$cm)")
a.set_title("(c) contact/sheet resistance (Eq. 9/10)"); a.legend(fontsize=8)

a = ax[1, 1]
a.plot(VG_S, synth.mu_true(ov_s), "k-", lw=2, label="true $\\mu$")
a.plot(VG_S, mu_sat, "m-", label="2P sat. deriv (Eq. 2), $V_{DS}$=-60 V")
a.set_xlabel("$V_G$ (V)"); a.set_ylabel("$\\mu$ (cm$^2$V$^{-1}$s$^{-1}$)")
a.set_title("(d) saturation-regime overestimation"); a.legend(fontsize=8)
a.text(0.02, 0.05, f"$r_{{2P}}$={r2p:.2f}, $r_{{4PP}}$={r4pp:.2f}",
       transform=a.transAxes, fontsize=9)

fig.tight_layout(rect=[0, 0, 1, 0.96])
fig.savefig(OUT / "fig_synthetic_validation.png", dpi=200)
fig.savefig(OUT / "fig_synthetic_validation.pdf")
print(f"outputs written to {OUT}")
