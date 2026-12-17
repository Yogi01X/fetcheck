"""Focused reported-value comparability and database-admission policy tests."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import sys

import pytest

if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fetcheck.admission import (  # noqa: E402
    DATABASE_STATUSES, assess_admission, with_admission,
)
from fetcheck.reported import compare_reported_mobility  # noqa: E402


def ideal_report():
    return {
        "record_id": "SYNTHETIC-IDEAL",
        "input_validity": "VALID",
        "applicability": "APPLICABLE",
        "completeness": "COMPLETE",
        "verdict": "PASS",
        "n_fail": 0,
        "n_warn": 0,
        "checks": [
            {"id": "fet.gca", "flag": "OK", "target": "model_applicability",
             "required": True, "detail": "GCA justified"},
            {"id": "fet.reliability_factor", "flag": "OK", "target": "measurement_reliability",
             "required": True, "detail": "Reliable transfer curve"},
            {"id": "fet.extraction_validity", "flag": "OK", "target": "extraction_validity",
             "required": True, "detail": "Fit and curve gates passed"},
        ],
        "estimates": [{
            "estimate_id": "fet.2p_effective",
            "quantity": "effective_mobility",
            "value": 10.0,
            "unit": "cm2_Vs",
            "method": "2P_linear_fit_x_reliability",
            "eligible": True,
            "uncertainty": {"standard_uncertainty": 0.5},
            "valid_window": {"gate_V": [-40.0, 0.0], "drain_V": -1.0},
            "conditions": {"temperature_K": 295.0},
        }],
        "recommended_estimate_id": "fet.2p_effective",
        "corrected": {"estimate_id": "fet.2p_effective", "value": 10.0},
        "reported": {
            "value_cm2_Vs": 10.1,
            "method": "effective",
            "comparable_estimate_id": "fet.2p_effective",
            "uncertainty": {"standard_uncertainty": 0.4},
            "conditions": {"temperature_K": 295.0, "drain_V": -1.0,
                           "gate_V": [-40.0, 0.0]},
        },
    }


def test_ideal_match_is_accepted_and_json_safe():
    report = ideal_report()
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "PASS"
    assert comparison["consistency"] == "CONSISTENT"
    assert comparison["ratio"] == pytest.approx(1.01)
    assert comparison["relative_difference"] == pytest.approx(0.01)
    assert comparison["uncertainty_aware"] is True
    assert comparison["discrepancy_flag"] is False

    admission = assess_admission(report, comparison)
    assert admission["measurement_reliability"] == "PASS"
    assert admission["model_applicability"] == "APPLICABLE"
    assert admission["extraction_validity"] == "VALID"
    assert admission["reported_value_consistency"] == "CONSISTENT"
    assert admission["uncertainty_assessment"] == "COMPLETE"
    assert admission["database_eligibility"] == "ACCEPTED"
    assert admission["database_eligibility"] in DATABASE_STATUSES
    json.dumps(admission, allow_nan=False)


def test_conservative_method_mapping_and_explicit_id_preference():
    report = ideal_report()
    # Without the explicit ID, all required conditions still match and the one
    # effective estimate is unambiguous.
    report["reported"].pop("comparable_estimate_id")
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "PASS"
    assert comparison["estimate_id"] == "fet.2p_effective"

    # An apparent candidate must not be selected for an effective declaration.
    apparent = copy.deepcopy(report["estimates"][0])
    apparent.update(estimate_id="fet.2p_linear_apparent", quantity="mobility",
                    method="2P_linear_fit", eligible=False)
    report["estimates"].insert(0, apparent)
    assert compare_reported_mobility(report)["estimate_id"] == "fet.2p_effective"


@pytest.mark.parametrize("reported_method,estimate_method,quantity,category", [
    ("2P linear", "2P_linear_fit", "mobility", "apparent_linear"),
    ("saturation", "2P_saturation_fit", "mobility", "apparent_saturation"),
    ("reliability-adjusted effective", "2P_linear_fit_x_reliability", "effective_mobility", "effective"),
    ("4PP", "4PP_Hofstein", "mobility", "four_probe"),
    ("contact-corrected", "2P_linear_contact_corrected", "mobility", "contact_corrected"),
])
def test_all_physical_method_categories_map_conservatively(
        reported_method, estimate_method, quantity, category):
    report = ideal_report()
    report["reported"]["method"] = reported_method
    report["reported"].pop("comparable_estimate_id")
    report["estimates"][0]["method"] = estimate_method
    report["estimates"][0]["quantity"] = quantity
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "PASS"
    assert comparison["comparison_category"] == category


def test_oscillation_and_unreliable_measurement_reject():
    report = ideal_report()
    report["checks"].append(
        {"id": "fet.oscillation", "flag": "FAIL", "target": "extraction_method",
         "required": True, "detail": "Alternating local slopes invalidate the fit"})
    report["verdict"] = "UNRELIABLE"
    report["n_fail"] = 1
    admission = assess_admission(report)
    assert admission["measurement_reliability"] == "UNRELIABLE"
    assert admission["extraction_validity"] == "INVALID"
    assert admission["database_eligibility"] == "REJECTED"


@pytest.mark.parametrize("check_id", ["fet.drain_polarity", "fet.probe_resolution"])
def test_failed_polarity_and_probe_gates_reject(check_id):
    report = ideal_report()
    report["checks"].append(
        {"id": check_id, "flag": "FAIL", "target": "extraction_method",
         "required": True, "detail": "Critical gate failed"})
    report["verdict"] = "UNRELIABLE"
    admission = assess_admission(report)
    assert admission["extraction_validity"] == "INVALID"
    assert admission["database_eligibility"] == "REJECTED"


def test_missing_precision_requires_review_not_acceptance():
    report = ideal_report()
    report["estimates"][0]["uncertainty"] = None
    report["reported"].pop("uncertainty")
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "PASS"  # Numeric agreement is still informative.
    assert comparison["uncertainty_status"] == "INCOMPLETE"
    assert comparison["review_required"] is True
    admission = assess_admission(report, comparison)
    assert admission["uncertainty_assessment"] == "INCOMPLETE"
    assert admission["database_eligibility"] == "REVIEW_REQUIRED"


def test_comparable_reported_mismatch_has_separate_flag_not_rejection():
    report = ideal_report()
    report["reported"]["value_cm2_Vs"] = 30.0
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "FAIL"
    assert comparison["ratio"] == pytest.approx(3.0)
    assert comparison["relative_difference"] == pytest.approx(2.0)
    assert comparison["discrepancy_flag"] is True
    admission = assess_admission(report, comparison)
    assert admission["reported_value_consistency"] == "DISCREPANT"
    assert admission["discrepancy_flag"] is True
    assert admission["extraction_validity"] == "VALID"
    assert admission["database_eligibility"] == "CONDITIONAL"


def test_noncomparable_reported_value_never_fabricates_ratio():
    report = ideal_report()
    report["reported"]["method"] = "2P_saturation"
    report["reported"].pop("comparable_estimate_id")
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "NOT_EVALUABLE"
    assert comparison["ratio"] is None
    assert comparison["relative_difference"] is None
    assert comparison["review_required"] is True
    admission = assess_admission(report, comparison)
    assert admission["reported_value_consistency"] == "NOT_EVALUABLE"
    assert admission["database_eligibility"] == "REVIEW_REQUIRED"


@pytest.mark.parametrize("method", [None, "", "mobility", "2P linear and saturation"])
def test_missing_or_ambiguous_method_is_not_pass(method):
    report = ideal_report()
    if method is None:
        report["reported"].pop("method")
    else:
        report["reported"]["method"] = method
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "NOT_EVALUABLE"
    assert comparison["ratio"] is None
    assert comparison["review_required"] is True
    assert assess_admission(report, comparison)["database_eligibility"] == "REVIEW_REQUIRED"


def test_condition_mismatch_overrides_explicit_link():
    report = ideal_report()
    report["reported"]["conditions"]["temperature_K"] = 350.0
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "NOT_EVALUABLE"
    assert comparison["conditions_comparable"] is False
    assert comparison["ratio"] is None


def test_uncertainty_can_explain_difference_beyond_fixed_tolerance():
    report = ideal_report()
    report["reported"]["value_cm2_Vs"] = 12.5
    report["reported"]["uncertainty"]["standard_uncertainty"] = 1.0
    report["estimates"][0]["uncertainty"]["standard_uncertainty"] = 1.0
    comparison = compare_reported_mobility(report)
    assert abs(comparison["relative_difference"]) > 0.20
    assert comparison["normalized_difference"] == pytest.approx(2.5 / 2 ** 0.5)
    assert "combined_standard_uncertainty" in comparison["consistency_basis"]
    assert comparison["status"] == "PASS"
    assert comparison["discrepancy_flag"] is False


def test_no_reported_value_does_not_block_complete_ideal_evidence():
    report = ideal_report()
    report["reported"] = None
    comparison = compare_reported_mobility(report)
    assert comparison["status"] == "NOT_APPLICABLE"
    assert comparison["review_required"] is False
    admission = assess_admission(report, comparison)
    assert admission["reported_value_consistency"] == "NOT_APPLICABLE"
    assert admission["database_eligibility"] == "ACCEPTED"


def test_caution_can_be_conditional_when_precision_is_complete():
    report = ideal_report()
    report["checks"].append(
        {"id": "fet.bias_dependence", "flag": "WARN", "target": "measurement_reliability",
         "required": True, "detail": "Residual bias dependence"})
    report["verdict"] = "CAUTION"
    report["n_warn"] = 1
    admission = assess_admission(report)
    assert admission["database_eligibility"] == "CONDITIONAL"


def test_enrichment_preserves_legacy_fields_and_input():
    report = ideal_report()
    original = copy.deepcopy(report)
    enriched = with_admission(report)
    assert report == original
    for key, value in original.items():
        assert enriched[key] == value
    assert enriched["corrected"] == original["corrected"]
    assert enriched["reported"] == original["reported"]
    assert enriched["database_eligibility"] == "ACCEPTED"
    assert enriched["admission"]["database_eligibility"] == "ACCEPTED"
    json.dumps(enriched, allow_nan=False)
