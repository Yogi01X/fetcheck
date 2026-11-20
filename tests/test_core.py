"""Core correctness tests for fetcheck (pytest-compatible, also runnable
directly: python test_core.py).

All data are SYNTHETIC from fetcheck.synth (GCA device with known mu(VG)
and RC(VG) by construction).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import os
if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import mobility, contact, reliability, assess_record  # noqa: E402
from fetcheck import synth  # noqa: E402


def test_hofstein_recovers_true_mobility():
    vg = np.arange(110.0, -41.0, -2.0)
    ids, vp1, vp2, ov = synth.transfer_4pp(vg, -3.0)
    _, mu = mobility.hofstein_4pp(vg, ids, vp1, vp2, synth.VTH,
                                  synth.D4P, synth.W4, synth.CI)
    sel = (ov >= 30) & np.isfinite(mu)
    err = np.max(np.abs(mu[sel] - synth.mu_true(ov[sel])) / synth.mu_true(ov[sel]))
    assert err < 1e-6, f"Hofstein error {err:.2e}"


def test_2p_derivative_underestimates():
    vg = np.arange(110.0, -41.0, -2.0)
    ids, ov = synth.transfer_2p(vg, -3.0)
    _, mu = mobility.derivative_linear(vg, ids, -3.0, synth.L2, synth.W2, synth.CI)
    i = np.argmin(np.abs(vg + 40.0))
    assert mu[i] / synth.mu_true(ov[i]) < 0.9


def test_contact_resistance_recovery():
    vds = np.linspace(0.0, -3.0, 31)
    for vg_fix in (0.0, -20.0, -40.0):
        ids, vp1, vp2 = synth.output_sweep_4pp(vg_fix, vds)
        res = contact.extract_resistances(vds, ids, vp1 - vp2, synth.L4, synth.D4P)
        rcw_in = synth.rc_w_true(np.array([synth.VTH - vg_fix]))[0]
        assert abs(res["rc"] * synth.W4 / rcw_in - 1) < 0.03, f"RC off at VG={vg_fix}"


def test_reliability_factor_bounds():
    vg = np.arange(110.0, -41.0, -2.0)
    ids, vp1, vp2, _ = synth.transfer_4pp(vg, -3.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        g4 = np.where(np.abs(vp1 - vp2) > 0, np.abs(ids / (vp1 - vp2)), 0.0)
    fit = mobility.fit_linear_regime(vg, g4, 1.0, synth.D4P, synth.W4,
                                     synth.CI, (-40.0, 80.0))
    r = reliability.reliability_factor(vg, g4, fit["slope"], (-40.0, 80.0))
    assert 0.5 <= r <= 1.5


def test_assess_record_flags_small_lw():
    vg = np.arange(110.0, -41.0, -2.0)
    ids, _ = synth.transfer_2p(vg, -3.0)
    record = {
        "record_id": "T1",
        "device": {"L_cm": synth.L2, "W_cm": synth.W2, "Ci_F_cm2": synth.CI},
        "measurement": {"technique": "fet_2p", "regime": "linear", "vds_V": -3.0,
                        "temperature_K": 295},
        "reported": {"mobility_cm2_Vs": 5.5, "method": "2P_saturation"},
        "curves": {"transfer_lin": {"vg_V": vg.tolist(),
                                    "ids_A": ids.tolist(), "vds_V": -3.0}},
        "options": {"vth_V": synth.VTH, "fit_range_lin": [-40.0, 0.0],
                    "r_refs": [-40.0, 0.0], "carrier_type": "hole", "gca_valid": True},
    }
    report = assess_record(record)
    assert report["verdict"] in ("CAUTION", "UNRELIABLE")
    corrected = report["corrected"]
    assert corrected["value"] < record["reported"]["mobility_cm2_Vs"]
    assert corrected["method"] == "2P_linear_fit_x_reliability"
    assert corrected["unit"] == "cm2_Vs"


def test_selfcheck_all_pass():
    from fetcheck.selfcheck import run_checks
    results = run_checks()
    assert results[-1]["passed"], \
        [r["name"] for r in results if not r["passed"]]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"[FAIL] {fn.__name__}: {exc}")
    sys.exit(1 if failed else 0)
