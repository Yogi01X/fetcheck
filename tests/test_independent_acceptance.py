"""Permanent FET-only regression for the independent 2026-12-15 P0 audit.

The source has seven false-PASS mutations and two valid controls. One additional
2P drain-polarity failure was found during remediation and is labelled separately.

No HallCheck/Q1D code is imported or executed.  The ideal records are forward
controls; the other cases must not retain their former false-PASS behavior.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fetcheck import assess_record  # noqa: E402
from fetcheck._report import validate_report  # noqa: E402


def independent_case(name):
    record = json.loads((ROOT / "examples" / (
        "record_4pp.json" if "4pp" in name else "record_2p.json")).read_text(encoding="utf-8"))
    curve = next(iter(record["curves"].values()))
    ids = np.asarray(curve["ids_A"])
    if name == "badfit":
        curve["ids_A"] = (ids * (1 + 0.86 * (-1.0) ** np.arange(ids.size))).tolist()
    if name == "reverse":
        curve["ids_A"] = ids[::-1].tolist()
    if name == "claim":
        record["reported"] = {"value_cm2_Vs": 340}
    if name == "tinyclaim":
        record["reported"] = {"value_cm2_Vs": 0.034}
    if name == "4pp_bias":
        record["measurement"]["bias"]["drain_V"] = 0.3
    if name == "4pp_type":
        record["measurement"]["technique"] = "fet_2p"
    if name == "4pp_zero":
        curve["vp2_V"] = (np.asarray(curve["vp1_V"]) - 1e-12).tolist()
    original = copy.deepcopy(record)
    report = assess_record(record)
    assert record == original
    validate_report(report)
    json.dumps(report, allow_nan=False)
    return report


@pytest.mark.parametrize("name", ["base", "4pp"])
def test_independent_valid_controls(name):
    report = independent_case(name)
    assert report["verdict"] == "PASS"
    assert report["corrected"]["value"] == pytest.approx(3.4, rel=1e-12)
    assert report["database_eligibility"] in {
        "ACCEPTED", "CONDITIONAL", "REVIEW_REQUIRED", "INSUFFICIENT_EVIDENCE",
    }


def test_independent_bad_fit_cannot_be_recommended():
    report = independent_case("badfit")
    assert report["verdict"] == "UNRELIABLE"
    assert report["extracted"]["fit_r2_lin"] == pytest.approx(0.2595731861030255)
    assert report["recommended_estimate_id"] is None
    assert report["corrected"] is None
    assert all(not item["eligible"] for item in report["estimates"])
    assert report["database_eligibility"] == "REJECTED"


def test_independent_reversed_trend_cannot_be_recommended():
    report = independent_case("reverse")
    assert report["verdict"] == "UNRELIABLE"
    assert report["recommended_estimate_id"] is None
    assert report["corrected"] is None
    assert any(item["id"] == "fet.accumulation_direction_lin" and item["flag"] == "FAIL"
               for item in report["checks"])
    assert report["database_eligibility"] == "REJECTED"


@pytest.mark.parametrize("name,ratio", [("claim", 100.0), ("tinyclaim", 0.01)])
def test_independent_discrepant_synthetic_anchor_is_flagged(name, ratio):
    report = independent_case(name)
    assert report["verdict"] == "CAUTION"
    assert report["reported_value_consistency"] == "DISCREPANT"
    assert report["reported_value_assessment"]["ratio"] == pytest.approx(ratio)
    assert report["reported_value_assessment"]["discrepancy_flag"] is True
    assert report["database_eligibility"] == "REVIEW_REQUIRED"


@pytest.mark.parametrize("name", ["4pp_bias", "4pp_type", "4pp_zero"])
def test_independent_invalid_4pp_cannot_be_recommended(name):
    report = independent_case(name)
    assert report["verdict"] == "UNRELIABLE"
    assert report["recommended_estimate_id"] is None
    assert report["corrected"] is None
    assert all(not item["eligible"] for item in report["estimates"])
    assert report["database_eligibility"] == "REJECTED"


@pytest.mark.parametrize("filename,estimate_id", [
    ("record_2p_diagnostics.json", "fet.2p_effective"),
    ("record_4pp_diagnostics.json", "fet.4pp_hofstein"),
])
def test_complete_synthetic_evidence_supports_accepted_admission(filename, estimate_id):
    record = json.loads((ROOT / "examples" / filename).read_text(encoding="utf-8"))
    report = assess_record(record)
    assert report["verdict"] == "PASS"
    assert report["database_eligibility"] == "ACCEPTED"
    assert report["recommended_estimate_id"] == estimate_id
    assert report["corrected"]["value"] == pytest.approx(3.4, rel=1e-12)
    assert report["uncertainty_assessment"] == "COMPLETE"
    assert report["reported_value_consistency"] == "CONSISTENT"
    validate_report(report)


def test_2p_drain_polarity_is_also_a_hard_gate():
    record = json.loads((ROOT / "examples" / "record_2p.json").read_text(encoding="utf-8"))
    record["measurement"]["bias"]["drain_V"] = 0.3
    report = assess_record(record)
    assert report["verdict"] == "UNRELIABLE"
    assert report["recommended_estimate_id"] is None
    assert any(item["id"] == "fet.drain_polarity_lin" and item["flag"] == "FAIL"
               for item in report["checks"])


def test_tiny_probe_difference_has_explicit_resolution_and_polarity_gates():
    report = independent_case("4pp_zero")
    checks = {item["id"]: item for item in report["checks"]}
    assert checks["fet.4pp_probe_delta_guard"]["flag"] == "FAIL"
    assert checks["fet.probe_window"]["value"]["valid_points"] == 0
