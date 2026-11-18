"""Built-in self-checks on the synthetic GCA device (`fetcheck check`).

Mirrors the `q1d_hall.py check` convention: runs a fixed battery of
PASS/FAIL tests against known-by-construction synthetic data and returns
a list of result dicts. No plotting, no file I/O.
"""

from __future__ import annotations

import numpy as np

from . import mobility, reliability, contact
from . import synth


def run_checks():
    """Run all self-checks; return list of dicts(name, value, criterion,
    passed) plus aggregate in the last entry."""
    results = []

    def add(name, value, criterion, passed):
        results.append(dict(name=name, value=float(value),
                            criterion=str(criterion), passed=bool(passed)))

    vg = np.arange(110.0, -41.0, -2.0)

    # 1. Hofstein 4PP recovers the true mobility
    ids4, vp1, vp2, ov = synth.transfer_4pp(vg, -3.0)
    _, mu_hof = mobility.hofstein_4pp(vg, ids4, vp1, vp2, synth.VTH,
                                      synth.D4P, synth.W4, synth.CI)
    sel = (ov >= 30) & np.isfinite(mu_hof)
    err = np.max(np.abs(mu_hof[sel] - synth.mu_true(ov[sel]))
                 / synth.mu_true(ov[sel]))
    add("Hofstein 4PP max rel. error (ov>=30V)", err, "<0.02", err < 0.02)

    # 2. 2P derivative underestimates on-state mobility (contact drop)
    ids2, ov2 = synth.transfer_2p(vg, -3.0)
    _, mu_2p = mobility.derivative_linear(vg, ids2, -3.0,
                                          synth.L2, synth.W2, synth.CI)
    i_on = int(np.argmin(np.abs(vg + 40.0)))
    ratio = mu_2p[i_on] / synth.mu_true(ov2[i_on])
    add("2P derivative mu/true at VG=-40V", ratio, "<0.9", ratio < 0.9)

    # 3. 2P saturation derivative overestimates near threshold
    vg_s = np.arange(10.0, -41.0, -2.0)
    ids_sat, ov_s = synth.saturation_2p(vg_s, -60.0)
    _, mu_sat = mobility.derivative_saturation(vg_s, ids_sat,
                                               synth.L2, synth.W2, synth.CI)
    near = np.abs(vg_s) <= 10.0
    over = np.nanmax(mu_sat[near] / synth.mu_true(ov_s[near]))
    add("2P saturation mu/true near threshold", over, ">1.2", over > 1.2)

    # 4. RC/RS recovery from output sweeps (Eq. 9/10)
    vds_sweep = np.linspace(0.0, -3.0, 31)
    err_rc = err_rs = 0.0
    for vg_fix in (0.0, -20.0, -40.0):
        ids_o, vp1_o, vp2_o = synth.output_sweep_4pp(vg_fix, vds_sweep)
        res = contact.extract_resistances(vds_sweep, ids_o, vp1_o - vp2_o,
                                          synth.L4, synth.D4P)
        rcw_in = synth.rc_w_true(np.array([synth.VTH - vg_fix]))[0]
        rsw_in = ((synth.L4 / synth.W4)
                  / synth.sheet_conductance(np.array([synth.VTH - vg_fix]))[0]
                  * synth.W4)
        err_rc = max(err_rc, abs(res["rc"] * synth.W4 / rcw_in - 1))
        err_rs = max(err_rs, abs(res["rs"] * synth.W4 / rsw_in - 1))
    add("RC*W max rel. error", err_rc, "<0.03", err_rc < 0.03)
    add("RS*W max rel. error", err_rs, "<0.05", err_rs < 0.05)

    # 5. Reliability factors: well-defined and r_4PP >= r_2P
    with np.errstate(divide="ignore", invalid="ignore"):
        g4 = np.where(np.abs(vp1 - vp2) > 0, np.abs(ids4 / (vp1 - vp2)), 0.0)
        g2 = np.where(np.abs(ids2) > 0, np.abs(ids2 / -3.0), 0.0)
    fit4 = mobility.fit_linear_regime(vg, g4, 1.0, synth.D4P, synth.W4,
                                      synth.CI, (-40.0, 80.0))
    fit2 = mobility.fit_linear_regime(vg, g2, 1.0, synth.L2, synth.W2,
                                      synth.CI, (-40.0, 60.0))
    r4 = reliability.reliability_factor(vg, g4, fit4["slope"], (-40.0, 80.0))
    r2 = reliability.reliability_factor(vg, g2, fit2["slope"], (-40.0, 60.0))
    add("r_4PP in [0.5, 1.5]", r4, "[0.5,1.5]", 0.5 <= r4 <= 1.5)
    add("r_4PP >= r_2P", r4 - r2, ">=0", r4 >= r2)

    n_fail = sum(not r["passed"] for r in results)
    results.append(dict(name="TOTAL", value=float(len(results) - n_fail),
                        criterion=f"{len(results)} checks", passed=n_fail == 0))
    return results
