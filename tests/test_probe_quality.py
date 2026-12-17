"""Focused tests for standalone 4PP probe-quality diagnostics."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import numpy as np

if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fetcheck.mobility import hofstein_4pp  # noqa: E402
from fetcheck.probe_quality import assess_probe_quality  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def _ideal():
    record = json.loads((ROOT / "examples" / "record_4pp.json").read_text(encoding="utf-8"))
    curve = record["curves"]["transfer_4pp"]
    geometry = record["device"]["geometry"]
    return {
        "vg": curve["vg_V"],
        "ids": curve["ids_A"],
        "vp1": curve["vp1_V"],
        "vp2": curve["vp2_V"],
        "vds": record["measurement"]["bias"]["drain_V"],
        "vth": record["analysis_options"]["threshold_V"],
        "L": geometry["channel_length_cm"],
        "W": geometry["channel_width_cm"],
        "Ci": record["device"]["gate_capacitance_F_cm2"],
        "d4p": record["device"]["probe_distance_cm"],
        "carrier_type": record["analysis_options"]["carrier_type"],
    }


def _assess(data=None, **options):
    data = _ideal() if data is None else data
    return assess_probe_quality(**data, options=options)


def _full_precision():
    return {
        "probe_voltage_resolution_V": [1e-8, 1e-8],
        "probe_voltage_noise_V": [1e-9, 1e-9],
        "current_resolution_A": 1e-12,
        "threshold_uncertainty_V": 0.01,
        "probe_spacing_uncertainty_cm": 1e-5,
        "probe_saturation": [False] * 19,
        "probe_input_resistance_ohm": 1e12,
    }


def test_ideal_record_valid_and_json_friendly_with_explicit_notes():
    result = _assess()
    assert result["valid"] is True
    assert all(result["valid_mask"])
    assert result["used_indices"] == list(range(19))
    np.testing.assert_allclose(result["mu_cm2_Vs"], 3.4, rtol=1e-12)
    assert result["check_status"]["uncertainty_precision"] == "NOTE"
    assert result["check_status"]["probe_saturation"] == "NOTE"
    assert result["check_status"]["probe_loading"] == "NOTE"
    assert result["uncertainty"]["complete"] is False
    assert result["reliability_complete"] is False
    json.dumps(result, allow_nan=False)


def test_reversed_drain_polarity_excludes_every_point():
    data = _ideal()
    data["vds"] = +0.3
    result = _assess(data)
    assert result["status"] == "FAIL"
    assert result["valid"] is False
    assert not any(result["valid_mask"])
    assert result["check_status"]["drain_polarity"] == "FAIL"
    assert all("drain_polarity" in reasons for reasons in result["exclusion_reasons"])


def test_tiny_probe_difference_fails_independently_of_finite_hofstein_mu():
    data = _ideal()
    vp1 = np.asarray(data["vp1"], dtype=float)
    data["vp2"] = (vp1 - 1e-12).tolist()
    _, raw_mu = hofstein_4pp(data["vg"], data["ids"], data["vp1"], data["vp2"],
                             data["vth"], data["d4p"], data["W"], data["Ci"],
                             min_overdrive=0.0, min_probe_delta=0.0)
    assert np.all(np.isfinite(raw_mu))  # A finite/huge quotient is not evidence of quality.
    _, guarded_mu = hofstein_4pp(data["vg"], data["ids"], data["vp1"], data["vp2"],
                                data["vth"], data["d4p"], data["W"], data["Ci"],
                                min_overdrive=0.0)
    assert np.all(np.isnan(guarded_mu))
    result = _assess(data)
    assert result["check_status"]["probe_delta_guard"] == "FAIL"
    assert not any(result["valid_mask"])
    assert all("probe_delta_below_guard" in item["reasons"] for item in result["excluded"])


def test_probe_order_and_source_drain_bounds_are_independent_checks():
    data = _ideal()
    data["vp2"][0] = data["vp1"][0] - 1e-3  # Reversed but still a resolved difference.
    data["vp1"][1] = +0.01  # Outside [VDS, 0] for a hole device.
    result = _assess(data)
    assert result["check_status"]["probe_order"] == "FAIL"
    assert result["check_status"]["probe_bounds"] == "FAIL"
    assert "probe_order" in result["exclusion_reasons"][0]
    assert "probe_outside_source_drain_bounds" in result["exclusion_reasons"][1]
    assert 0 in result["excluded_indices"] and 1 in result["excluded_indices"]


def test_local_overdrive_and_saturation_exclude_only_affected_points():
    data = _ideal()
    data["vg"][0] = data["vth"] + 1.0
    options = {"probe_saturation": [False] * 19}
    options["probe_saturation"][2] = True
    result = _assess(data, **options)
    assert result["check_status"]["local_overdrive"] == "OK"  # configured exclusion, not a global physics failure
    assert result["check_status"]["probe_saturation"] == "FAIL"
    assert "local_overdrive" in result["exclusion_reasons"][0]
    assert "probe_saturation" in result["exclusion_reasons"][2]
    assert result["used_indices"] == [1] + list(range(3, 19))


def test_voltage_resolution_snr_guard_and_missing_precision_note():
    data = _ideal()
    vp1 = np.asarray(data["vp1"], dtype=float)
    data["vp2"] = (vp1 + 2e-6).tolist()  # Above the 1 uV numerical guard.
    low_snr = _assess(data, probe_voltage_resolution_V=0.01, min_snr=3.0)
    assert low_snr["check_status"]["probe_delta_snr"] == "FAIL"
    assert not any(low_snr["valid_mask"])
    assert all("probe_delta_snr" in reasons for reasons in low_snr["exclusion_reasons"])

    partial = _assess(probe_voltage_resolution_V=1e-8)
    assert partial["valid"] is True
    assert partial["check_status"]["probe_delta_snr"] == "NOTE"
    assert partial["uncertainty"]["status"] == "NOTE"
    assert "vp1_noise_V" in partial["uncertainty"]["missing_inputs"]


def test_current_resolution_snr_guard():
    result = _assess(current_resolution_A=1e-6, min_current_snr=3.0)
    assert result["check_status"]["current_snr"] == "FAIL"
    assert not any(result["valid_mask"])


def test_analytical_uncertainty_matches_finite_differences_and_quadrature():
    options = _full_precision()
    result = _assess(**options)
    assert result["uncertainty"]["complete"] is True
    assert result["uncertainty"]["status"] == "OK"
    mu = np.asarray(result["mu_cm2_Vs"])
    components = result["uncertainty"]["components_cm2_Vs"]

    step = 1e-5
    data_plus, data_minus = _ideal(), _ideal()
    data_plus["vth"] += step
    data_minus["vth"] -= step
    mu_plus = np.asarray(_assess(data_plus, **options)["mu_cm2_Vs"])
    mu_minus = np.asarray(_assess(data_minus, **options)["mu_cm2_Vs"])
    expected_vth = np.abs((mu_plus - mu_minus) / (2 * step)) * options["threshold_uncertainty_V"]
    np.testing.assert_allclose(components["threshold"], expected_vth, rtol=2e-8, atol=1e-12)

    step = 1e-7
    data_plus, data_minus = _ideal(), _ideal()
    data_plus["vp1"] = (np.asarray(data_plus["vp1"]) + step).tolist()
    data_minus["vp1"] = (np.asarray(data_minus["vp1"]) - step).tolist()
    mu_plus = np.asarray(_assess(data_plus, **options)["mu_cm2_Vs"])
    mu_minus = np.asarray(_assess(data_minus, **options)["mu_cm2_Vs"])
    expected_vp1 = np.abs((mu_plus - mu_minus) / (2 * step)) * np.sqrt(
        options["probe_voltage_resolution_V"][0] ** 2 / 12
        + options["probe_voltage_noise_V"][0] ** 2
    )
    np.testing.assert_allclose(components["vp1"], expected_vp1, rtol=2e-7, atol=1e-10)

    expected_current = mu * (options["current_resolution_A"] / np.sqrt(12)) / np.abs(_ideal()["ids"])
    expected_spacing = mu * options["probe_spacing_uncertainty_cm"] / _ideal()["d4p"]
    np.testing.assert_allclose(components["current"], expected_current, rtol=1e-12)
    np.testing.assert_allclose(components["probe_spacing"], expected_spacing, rtol=1e-12)
    expected_total = np.sqrt(sum(np.asarray(components[key]) ** 2 for key in
                                 ("probe_voltage", "threshold", "current", "probe_spacing")))
    np.testing.assert_allclose(result["mu_standard_uncertainty_cm2_Vs"], expected_total,
                               rtol=1e-12)
    json.dumps(result, allow_nan=False)


def test_spacing_geometry_and_spacing_uncertainty():
    data = _ideal()
    data["d4p"] = data["L"] + 0.001
    result = _assess(data)
    assert result["check_status"]["geometry_probe_spacing"] == "FAIL"
    assert result["valid"] is False
    assert all("geometry_or_probe_spacing" in reasons for reasons in result["exclusion_reasons"])

    data = _ideal()
    good = _assess(data, probe_spacing_uncertainty_cm=0.001)
    assert np.all(np.asarray(good["uncertainty"]["components_cm2_Vs"]["probe_spacing"]) > 0)
    assert good["uncertainty"]["complete"] is False


def test_probe_loading_is_unknown_unless_evidence_is_supplied():
    unknown = _assess()
    loading_check = next(c for c in unknown["checks"] if c["id"] == "probe_loading")
    assert loading_check["status"] == "UNKNOWN"
    assert unknown["valid"] is True

    low = _assess(probe_input_resistance_ohm=1e3, min_probe_loading_ratio=100)
    assert low["check_status"]["probe_loading"] == "FAIL"
    assert not any(low["valid_mask"])

    high = _assess(probe_input_resistance_ohm=1e12, min_probe_loading_ratio=100)
    assert high["check_status"]["probe_loading"] == "OK"
    assert high["valid"] is True
