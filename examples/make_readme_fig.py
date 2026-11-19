"""Generate the README illustration for fetcheck (SYNTHETIC device data).

One figure, two panels, telling the whole story:
  (a) what contact resistance does to a reported mobility;
  (b) how fetcheck recovers the truth (Hofstein 4PP + reliability factor).

Rerun: python examples/make_readme_fig.py
Output: docs/figures/fig_mobility_distortion.png
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import mobility, reliability, synth  # noqa: E402

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

VG = np.arange(110.0, -41.0, -2.0)
ids4, vp1, vp2, ov = synth.transfer_4pp(VG, -3.0)
_, mu_hof = mobility.hofstein_4pp(VG, ids4, vp1, vp2, synth.VTH,
                                  synth.D4P, synth.W4, synth.CI)

fig, ax = plt.subplots(1, 2, figsize=(10.5, 4.2))
fig.subplots_adjust(wspace=0.28)

# (a) distortion
a = ax[0]
a.plot(VG, synth.mu_true(ov), "k-", lw=2.2, label="true $\\mu(V_G)$")
for vds, c in [(-0.5, "tab:blue"), (-3.0, "tab:orange"), (-18.0, "tab:green")]:
    ids2, _ = synth.transfer_2p(VG, vds)
    _, mu2 = mobility.derivative_linear(VG, ids2, vds,
                                        synth.L2, synth.W2, synth.CI)
    a.plot(VG, mu2, color=c, lw=1.4,
           label=f"2P derivative, $V_{{DS}}$={vds} V")
a.annotate("underestimated\n(contact voltage drop)", xy=(-25, 3.3),
           xytext=(-30, 9.3), fontsize=9, color="tab:blue",
           arrowprops=dict(arrowstyle="->", color="tab:blue", lw=1))
a.annotate("near-threshold hump\n($\\partial R_C/\\partial V_G$)",
           xy=(12, 4.9), xytext=(-40, 9.2), fontsize=9, color="tab:orange",
           arrowprops=dict(arrowstyle="->", color="tab:orange", lw=1))
a.set_xlim(-45, 85); a.set_ylim(0, 12)
a.set_xlabel("$V_G$ (V)")
a.set_ylabel("apparent $\\mu$ (cm$^2$V$^{-1}$s$^{-1}$)")
a.set_title("(a) What contact resistance does to a reported $\\mu$",
            fontsize=10)
a.legend(fontsize=7.5, loc="upper right", frameon=False)

# (b) recovery
a = ax[1]
a.plot(VG, synth.mu_true(ov), "k-", lw=2.2, label="true $\\mu(V_G)$")
ids2, _ = synth.transfer_2p(VG, -3.0)
_, mu2 = mobility.derivative_linear(VG, ids2, -3.0,
                                    synth.L2, synth.W2, synth.CI)
a.plot(VG, mu2, color="tab:orange", lw=1.2, alpha=0.75,
       label="2P derivative (apparent)")
a.plot(VG, mu_hof, "o", color="tab:red", ms=4,
       label="4PP Hofstein (Eq. 8)")
with np.errstate(divide="ignore", invalid="ignore"):
    g4 = np.where(np.abs(vp1 - vp2) > 0, np.abs(ids4 / (vp1 - vp2)), 0.0)
    g2 = np.where(np.abs(ids2) > 0, np.abs(ids2 / -3.0), 0.0)
fit4 = mobility.fit_linear_regime(VG, g4, 1.0, synth.D4P, synth.W4,
                                  synth.CI, (-40, 80))
fit2 = mobility.fit_linear_regime(VG, g2, 1.0, synth.L2, synth.W2,
                                  synth.CI, (-40, 60))
r4 = reliability.reliability_factor(VG, g4, fit4["slope"], (-40, 80))
r2 = reliability.reliability_factor(VG, g2, fit2["slope"], (-40, 60))
a.text(0.03, 0.06,
       f"reliability factor: $r_{{4PP}}$={r4:.2f} vs $r_{{2P}}$={r2:.2f}",
       transform=a.transAxes, fontsize=9,
       bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="0.7"))
a.set_xlim(-45, 85); a.set_ylim(0, 12)
a.set_xlabel("$V_G$ (V)")
a.set_ylabel("$\\mu$ (cm$^2$V$^{-1}$s$^{-1}$)")
a.set_title("(b) How fetcheck recovers it", fontsize=10)
a.legend(fontsize=7.5, loc="upper right", frameon=False)

fig.suptitle("SYNTHETIC demonstration device "
             "($\\mu(V_G)$, $R_C(V_G)$ known by construction)",
             fontsize=9, color="0.45", y=0.995)
fig.tight_layout(rect=[0, 0, 1, 0.96])
fig.savefig(OUT / "fig_mobility_distortion.png", dpi=180)
print("saved", OUT / "fig_mobility_distortion.png")
