import numpy as np
import pytest

from evaluation.run_recheck_20261216_fetcheck import case
from fetcheck.mobility import hofstein_4pp
from fetcheck.probe_quality import assess_probe_quality
from fetcheck.record import assess_record


NEW_FAILURES = ["4pp_current", "4pp_sign_mix", "4pp_invert", "4pp_flat", "4pp_one", "4pp_drop"]


def estimate4(report):
    return next(item for item in report["estimates"] if item["estimate_id"] == "fet.4pp_hofstein")


@pytest.mark.parametrize("name", NEW_FAILURES)
def test_new_independent_4pp_failures_retain_only_ineligible_diagnostics(name):
    report = assess_record(case(name))
    estimate = estimate4(report)
    assert report["recommended_estimate_id"] is None
    assert report["corrected"] is None
    assert report["database_eligibility"] == "REJECTED"
    assert report["reported_value_consistency"] == "NOT_EVALUABLE"
    assert estimate["eligible"] is False
    assert estimate["quantity"] == "diagnostic_mobility_quotient"
    assert np.isfinite(estimate["value"])
    assert report["extracted"]["probe_quality"]["recommendation_blocking_failures"]


@pytest.mark.parametrize("name", ["4pp", "declared_current_reversed", "declared_all_reversed"])
def test_explicit_whole_instrument_sign_convention_controls(name):
    report = assess_record(case(name))
    assert report["verdict"] == "PASS"
    assert report["recommended_estimate_id"] == "fet.4pp_hofstein"
    assert report["corrected"]["value"] == pytest.approx(3.4, abs=1e-12)
    assert estimate4(report)["quantity"] == "mobility"
    assert estimate4(report)["eligible"] is True


@pytest.mark.parametrize("option", ["uniform_conductivity_valid", "threshold_declaration_valid", "probe_shunting_valid"])
def test_known_model_contradiction_blocks_despite_finite_quotient(option):
    record = case("4pp")
    record["analysis_options"][option] = False
    report = assess_record(record)
    assert report["recommended_estimate_id"] is None
    assert report["corrected"] is None
    assert report["database_eligibility"] == "REJECTED"
    assert estimate4(report)["eligible"] is False


def test_signed_mobility_helper_does_not_abs_normalize_reversed_current():
    record = case("4pp_current")
    curve = record["curves"]["transfer_4pp"]
    mask, values = hofstein_4pp(
        curve["vg_V"], curve["ids_A"], curve["vp1_V"], curve["vp2_V"],
        0.0, 0.054, 0.012, 1.15e-8, min_overdrive=0.0, current_sign=-1)
    assert np.all(mask)
    assert np.all(np.isnan(values))


def test_nonzero_source_reference_with_reversed_instrument_convention():
    record = case("4pp")
    curve = record["curves"]["transfer_4pp"]
    source = 5.0
    curve["ids_A"] = (-np.asarray(curve["ids_A"])).tolist()
    curve["vp1_V"] = (source - np.asarray(curve["vp1_V"])).tolist()
    curve["vp2_V"] = (source - np.asarray(curve["vp2_V"])).tolist()
    curve["vds_V"] = source - record["measurement"]["bias"]["drain_V"]
    record["analysis_options"].update(
        source_potential_V=source,
        current_sign_convention="instrument_reversed",
        voltage_sign_convention="instrument_reversed")
    report = assess_record(record)
    assert report["verdict"] == "PASS"
    assert report["corrected"]["value"] == pytest.approx(3.4, abs=1e-12)


def test_explicit_detection_limit_gives_insufficient_not_reliable_zero():
    record = case("4pp_flat")
    record["analysis_options"].update(
        current_detection_limit_A=1e-9, current_noise_A=1e-10,
        current_measurement_status="true_low_current")
    report = assess_record(record)
    assert report["verdict"] == "CAUTION"
    assert report["database_eligibility"] == "INSUFFICIENT_EVIDENCE"
    assert report["recommended_estimate_id"] is None
    assert estimate4(report)["value"] == 0.0
    assert estimate4(report)["eligible"] is False
    detection = next(item for item in report["extracted"]["probe_quality"]["checks"]
                     if item["id"] == "current_detection")
    assert detection["status"] == "below_detection_limit"


def test_true_low_current_requires_and_uses_metrological_evidence():
    record = case("4pp")
    curve = record["curves"]["transfer_4pp"]
    curve["ids_A"] = (np.asarray(curve["ids_A"]) * 1e-6).tolist()
    record["analysis_options"].update(
        current_detection_limit_A=1e-15, current_noise_A=1e-15,
        current_resolution_A=1e-15, current_measurement_status="true_low_current",
        probe_voltage_resolution_V=1e-9, probe_voltage_noise_V=1e-9,
        threshold_uncertainty_V=1e-4, probe_spacing_uncertainty_cm=1e-6,
        n_perturbations=50)
    report = assess_record(record)
    assert report["recommended_estimate_id"] == "fet.4pp_hofstein"
    assert report["corrected"]["value"] == pytest.approx(3.4e-6, abs=1e-18)
    record["analysis_options"].pop("current_detection_limit_A")
    insufficient = assess_record(record)
    assert insufficient["recommended_estimate_id"] is None
    assert insufficient["database_eligibility"] == "REJECTED"


def test_explicit_failed_measurement_blocks_nonzero_diagnostic_result():
    record = case("4pp")
    record["analysis_options"]["current_measurement_status"] = "failed"
    report = assess_record(record)
    assert report["verdict"] == "UNRELIABLE"
    assert report["recommended_estimate_id"] is None
    assert estimate4(report)["eligible"] is False
    assert "current_measurement_evidence" in report["extracted"]["probe_quality"]["recommendation_blocking_failures"]


def _quality_from_record(record, options=None):
    curve = record["curves"]["transfer_4pp"]
    return assess_probe_quality(
        curve["vg_V"], curve["ids_A"], curve["vp1_V"], curve["vp2_V"],
        record["measurement"]["bias"]["drain_V"], 0.0, 0.06, 0.012,
        1.15e-8, 0.054, "hole", options or {})


def test_leave_one_out_median_influence_is_not_hidden():
    record = case("4pp")
    for key in ("vg_V", "ids_A", "vp1_V", "vp2_V"):
        record["curves"]["transfer_4pp"][key] = record["curves"]["transfer_4pp"][key][:3]
    record["curves"]["transfer_4pp"]["ids_A"][-1] *= 30
    quality = _quality_from_record(record)
    influence = next(item for item in quality["checks"] if item["id"] == "median_outlier_influence")
    assert influence["flag"] == "FAIL"
    assert quality["scientifically_recommendable"] is False


def test_seeded_perturbation_instability_blocks_recommendation():
    quality = _quality_from_record(case("4pp"), {
        "current_resolution_A": 1e-12, "current_noise_A": 1e-10,
        "probe_voltage_resolution_V": 1e-9, "probe_voltage_noise_V": 1e-7,
        "threshold_uncertainty_V": 0.01, "probe_spacing_uncertainty_cm": 1e-6,
        "current_measurement_status": "measured", "n_perturbations": 30,
        "max_perturbation_relative_std": 0.0,
    })
    stability = next(item for item in quality["checks"] if item["id"] == "perturbation_stability")
    assert stability["flag"] == "FAIL"
    assert quality["perturbation_stability"]["seed"] == 20261216
    assert quality["scientifically_recommendable"] is False
