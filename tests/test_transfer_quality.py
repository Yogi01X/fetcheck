"""Unit tests for standalone transfer-shape and fit-quality diagnostics."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import numpy as np
import pytest

if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fetcheck import mobility  # noqa: E402
from fetcheck import transfer_quality as tq  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def _ideal_record():
    return json.loads((ROOT / "examples" / "record_2p.json").read_text(encoding="utf-8"))


def _ideal_inputs():
    record = _ideal_record()
    curve = record["curves"]["transfer_linear"]
    geometry = record["device"]["geometry"]
    kwargs = dict(
        vth=record["analysis_options"]["threshold_V"],
        carrier_type="hole",
        fit_range=record["analysis_options"]["fit_range_V"],
        regime="linear",
        vds=record["measurement"]["bias"]["drain_V"],
        L=geometry["channel_length_cm"],
        W=geometry["channel_width_cm"],
        Ci=record["device"]["gate_capacitance_F_cm2"],
    )
    return (np.asarray(curve["vg_V"], dtype=float),
            np.asarray(curve["ids_A"], dtype=float), kwargs)


def test_ideal_curve_passes_and_is_strictly_json_serializable():
    vg, ids, kwargs = _ideal_inputs()
    summary, masks = tq.assess_transfer_quality(vg, ids, **kwargs)
    assert summary["verdict"] == "PASS"
    assert summary["fit"]["r2"] == pytest.approx(1.0)
    assert summary["fit"]["mu"] == pytest.approx(3.4)
    assert summary["accumulation"]["wrong_accumulation_direction"] is False
    assert summary["accumulation"]["positive_gm_fraction"] == pytest.approx(1.0)
    assert summary["used_indices"] == list(range(vg.size))
    assert np.all(masks["used"])
    assert not np.any(masks["excluded"])
    assert all(mask.dtype == np.bool_ and mask.shape == vg.shape
               for mask in masks.values())
    json.dumps(summary, allow_nan=False)
    assert all(item["status"] == "NOTE" and item["result"] == "unknown"
               for item in summary["ancillary"].values())


def test_p0_alternating_current_is_unreliable_with_expected_r2():
    vg, ids, kwargs = _ideal_inputs()
    oscillating = ids * (1.0 + 0.86 * (-1.0) ** np.arange(ids.size))
    summary, masks = tq.assess_transfer_quality(vg, oscillating, **kwargs)
    assert summary["fit"]["r2"] == pytest.approx(0.2595731861, abs=1e-9)
    assert summary["verdict"] == "UNRELIABLE"
    assert summary["accumulation"]["positive_gm_fraction"] == pytest.approx(0.5)
    assert summary["accumulation"]["wrong_accumulation_direction"]
    assert summary["accumulation"]["nonmonotonic"]
    assert np.any(masks["monotonicity_violation"])
    codes = {flag["code"] for flag in summary["flags"]}
    assert "WRONG_ACCUMULATION_DIRECTION" in codes
    assert "NONMONOTONIC_ACCUMULATION" in codes
    # The shape evidence, rather than R2 alone, drives the hard failure.
    assert summary["residual_quality"]["r2_decision_rule"].startswith("R2 alone")


def test_p0_reversed_current_has_perfect_r2_but_wrong_direction():
    vg, ids, kwargs = _ideal_inputs()
    assert np.all(np.diff(vg) < 0)  # fixed monotonically descending VG
    summary, masks = tq.assess_transfer_quality(vg, ids[::-1], **kwargs)
    assert summary["fit"]["r2"] == pytest.approx(1.0)
    assert summary["verdict"] == "UNRELIABLE"
    assert summary["accumulation"]["positive_gm_fraction"] == pytest.approx(0.0)
    assert summary["accumulation"]["median_local_gm_A_per_V"] < 0
    assert summary["accumulation"]["wrong_accumulation_direction"]
    assert np.all(masks["nonpositive_local_gm"])
    codes = {flag["code"] for flag in summary["flags"]}
    assert "WRONG_ACCUMULATION_DIRECTION" in codes
    assert "LOW_OR_UNDEFINED_R2" not in codes


def test_polarity_normalization_for_holes_and_electrons():
    vg = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    ids = np.array([-1.0, -2.0, -3.0, -4.0, -5.0])
    u, j = tq.normalize_accumulation(vg, ids, 0.0, "p-type")
    np.testing.assert_allclose(u, [2, 1, 0, -1, -2])
    np.testing.assert_allclose(j, [1, 2, 3, 4, 5])
    u, j = tq.normalize_accumulation(vg, -ids, 0.0, "n-type")
    np.testing.assert_allclose(u, vg)
    np.testing.assert_allclose(j, [1, 2, 3, 4, 5])


def test_used_excluded_indices_and_reasons_are_explicit():
    vg, ids, kwargs = _ideal_inputs()
    vg = np.concatenate(([5.0], vg, [np.nan]))
    ids = np.concatenate(([-1e-12], ids, [np.nan]))
    summary, masks = tq.assess_transfer_quality(vg, ids, **kwargs)
    reasons = {point["index"]: point["reasons"] for point in summary["excluded_points"]}
    assert reasons[0] == ["outside_fit_window", "below_min_overdrive"]
    assert reasons[vg.size - 1] == ["non_finite_input"]
    assert not masks["used"][0]
    assert not masks["used"][-1]
    assert summary["fit"]["used_indices"] == list(range(1, vg.size - 1))


def test_fit_window_and_threshold_sensitivity_detect_changed_slope():
    vg = -np.linspace(5.0, 100.0, 20)
    overdrive = -vg
    magnitude = np.where(overdrive <= 40, 3.0 * overdrive,
                         120.0 + 0.2 * (overdrive - 40.0)) * 1e-9
    ids = -magnitude
    base = dict(vth=0.0, carrier_type="hole", fit_range=(-100.0, -5.0),
                vds=-0.3, L=0.06, W=0.012, Ci=1.15e-8)
    summary, _ = tq.assess_transfer_quality(
        vg, ids, fit_window_ranges=[(-100.0, -40.0)],
        threshold_candidates=[-40.0], **base)
    assert summary["fit_window_sensitivity"]["status"] == "CAUTION"
    assert summary["fit_window_sensitivity"]["max_relative_mu_change"] > 0.1
    assert summary["threshold_sensitivity"]["status"] == "CAUTION"
    assert summary["threshold_sensitivity"]["max_relative_mu_change"] > 0.1
    assert "FIT_WINDOW_SENSITIVE" in {flag["code"] for flag in summary["flags"]}
    assert "THRESHOLD_SENSITIVE" in {flag["code"] for flag in summary["flags"]}


def test_ideal_sensitivity_is_stable_at_supplied_values():
    vg, ids, kwargs = _ideal_inputs()
    summary, _ = tq.assess_transfer_quality(
        vg, ids, fit_window_ranges=[(-100, -20), (-90, -10)],
        threshold_candidates=[-5.0, 5.0], **kwargs)
    assert summary["fit_window_sensitivity"]["status"] == "OK"
    assert summary["threshold_sensitivity"]["status"] == "OK"
    assert summary["fit_window_sensitivity"]["max_relative_mu_change"] < 1e-12
    assert summary["threshold_sensitivity"]["max_relative_mu_change"] < 1e-12


def test_linear_fit_preserves_keys_and_adds_aligned_uncertainty():
    vg, ids, kwargs = _ideal_inputs()
    fit = mobility.fit_linear_regime(
        vg, ids, kwargs["vds"], kwargs["L"], kwargs["W"], kwargs["Ci"],
        kwargs["fit_range"])
    assert {"mu", "slope", "intercept", "r2", "vth_x", "n",
            "fit_range", "ss_res"}.issubset(fit)
    assert fit["used_indices"] == list(range(vg.size))
    assert fit["excluded_indices"] == []
    assert len(fit["residuals"]) == fit["n"]
    assert max(abs(value) for value in fit["residuals"]) < 1e-18
    assert fit["residual_df"] == vg.size - 2
    assert fit["standard_errors"]["slope"] == fit["slope_se"]
    assert fit["ci95"]["slope"][0] <= fit["slope"] <= fit["ci95"]["slope"][1]
    assert fit["ci95"]["mu"][0] <= fit["mu"] <= fit["ci95"]["mu"][1]
    assert fit["bootstrap"] is None
    assert any("not device replicates" in text for text in fit["uncertainty_assumptions"])


@pytest.mark.parametrize("method", ["residual", "pairs"])
def test_bootstrap_is_seeded_reproducible_and_states_assumptions(method):
    rng = np.random.default_rng(42)
    vg = np.linspace(-100.0, -10.0, 20)
    ids = -2e-9 * (-vg) + rng.normal(0.0, 2e-10, vg.size)
    args = (vg, ids, -0.3, 0.06, 0.012, 1.15e-8, (-100, -10))
    first = mobility.fit_linear_regime(*args, n_bootstrap=50,
                                       bootstrap_method=method, random_state=17)
    second = mobility.fit_linear_regime(*args, n_bootstrap=50,
                                        bootstrap_method=method, random_state=17)
    different = mobility.fit_linear_regime(*args, n_bootstrap=50,
                                           bootstrap_method=method, random_state=18)
    assert first["bootstrap"] == second["bootstrap"]
    assert first["bootstrap"] != different["bootstrap"]
    assert first["bootstrap"]["method"] == method
    assert first["bootstrap"]["n_requested"] == 50
    assert first["bootstrap"]["estimates"]["mu"]["n_successful"] > 40
    assumptions = " ".join(first["bootstrap"]["assumptions"])
    assert "not device replicates" in assumptions
    assert method in ("residual", "pairs")


def test_saturation_fit_reports_root_residuals_and_positive_mu_interval():
    vg = np.linspace(0.0, 10.0, 11)
    root = 0.02 * (vg + 2.0)
    ids = -(root**2)
    fit = mobility.fit_saturation_regime(vg, ids, 0.06, 0.012, 1.15e-8,
                                         (0.0, 10.0))
    assert fit["r2"] == pytest.approx(1.0)
    assert len(fit["residuals"]) == fit["n"]
    assert fit["mu"] == pytest.approx(2 * 0.06 / (0.012 * 1.15e-8) * 0.02**2)
    assert fit["ci95"]["mu"][0] >= 0
    assert fit["ci95"]["mu"][1] >= fit["mu"]


def test_missing_optional_evidence_is_note_not_reliability_claim():
    helpers = [
        tq.assess_hysteresis(),
        tq.assess_sweep_rate(),
        tq.assess_leakage(),
        tq.assess_current_resolution(),
    ]
    for result in helpers:
        assert result["status"] == "NOTE"
        assert result["result"] == "unknown"
        assert "not evidence of reliability" in result["reason"]
    no_overlap = tq.assess_sweep_rate([
        {"rate_V_s": 1, "vg_V": [0, 1, 2], "ids_A": [0, 1, 2]},
        {"rate_V_s": 2, "vg_V": [3, 4, 5], "ids_A": [0, 1, 2]},
    ])
    assert no_overlap["status"] == "NOTE" and no_overlap["result"] == "unknown"
    no_finite_current = tq.assess_current_resolution([np.nan, np.nan], resolution_A=1e-12)
    assert no_finite_current["status"] == "NOTE"
    assert no_finite_current["result"] == "unknown"


def test_supplied_ancillary_evidence_is_assessed_quantitatively():
    vg, ids, _ = _ideal_inputs()
    hysteresis = tq.assess_hysteresis(vg, ids, vg[::-1], ids[::-1])
    assert hysteresis["status"] == "OK"
    assert hysteresis["normalized_area"] == pytest.approx(0.0, abs=1e-12)
    leakage = tq.assess_leakage(ids, gate_current=np.full(ids.shape, 1e-12))
    assert leakage["status"] == "OK"
    assert leakage["max_abs_ig_over_ids"] > 0
    resolution = tq.assess_current_resolution(ids, resolution_A=1e-7)
    assert resolution["status"] == "CAUTION"
    assert resolution["affected_fraction"] > 0
    sweeps = [
        {"rate_V_s": 1.0, "vg_V": vg, "ids_A": ids},
        {"rate_V_s": 5.0, "vg_V": vg, "ids_A": ids},
    ]
    rate = tq.assess_sweep_rate(sweeps)
    assert rate["status"] == "OK"
    assert rate["max_normalized_current_difference"] == pytest.approx(0.0)


def test_threshold_overrides_are_reported_as_engineering_assumptions():
    vg, ids, kwargs = _ideal_inputs()
    summary, _ = tq.assess_transfer_quality(
        vg, ids, thresholds={"min_r2": 0.999}, **kwargs)
    assert summary["engineering_assumptions"]["thresholds"]["min_r2"] == 0.999
    assert "not universal" in summary["engineering_assumptions"]["status"]
    with pytest.raises(ValueError, match="unknown quality thresholds"):
        tq.assess_transfer_quality(vg, ids, thresholds={"magic": 1}, **kwargs)
