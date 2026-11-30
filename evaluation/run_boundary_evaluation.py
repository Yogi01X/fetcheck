"""Deterministic synthetic boundary evaluation for fetcheck.

This is an implementation test, not independent scientific validation. Numeric
expectations come from explicit forward formulas below (constant-mobility GCA
and quadratic conductance), rather than from calling the extraction functions.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fetcheck import assess_record  # noqa: E402
from fetcheck._report import validate_report  # noqa: E402

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "boundary_scores.json"
BUCKETS = (
    "valid_2p_reliability",
    "deep_linear_mid_bias",
    "gca_applicability",
    "input_units",
    "gated_4pp",
    "estimate_eligibility",
)
REL_TOL = 1e-9
ABS_TOL = 1e-12
L_CM = 0.06
W_CM = 0.012
D4P_CM = 0.054
CI_F_CM2 = 11.5e-9
VTH_V = 0.0
PROBE_SOURCE_CM = 0.003
PROBE_DRAIN_CM = 0.057


def _metadata(record_id):
    return {
        "schema_version": "0.2.0",
        "record_id": record_id,
        "source": {
            "type": "synthetic_boundary",
            "location": "evaluation/run_boundary_evaluation.py",
            "limitations": "Implementation test only; not scientific validation.",
        },
    }


def forward_2p(overdrive, vds, mu, length=L_CM, width=W_CM):
    """Contact-free constant-mobility GCA current, with p-type signs."""
    ov = np.maximum(np.asarray(overdrive, dtype=float), 0.0)
    magnitude = (width / length) * CI_F_CM2 * mu * (
        ov * abs(vds) - 0.5 * vds**2
    )
    return -magnitude


def base_2p(record_id="boundary", overdrive=None, vds=-0.3, mu=1.75,
            length=L_CM, width=W_CM):
    if overdrive is None:
        overdrive = np.array([10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0])
    ov = np.asarray(overdrive, dtype=float)
    vg = -ov
    ids = forward_2p(ov, vds, mu, length, width)
    record = _metadata(record_id)
    record.update({
        "device": {
            "geometry": {"channel_length_cm": length, "channel_width_cm": width},
            "gate_capacitance_F_cm2": CI_F_CM2,
        },
        "measurement": {
            "technique": "fet_2p", "bias": {"drain_V": vds},
            "regime": "linear", "temperature_K": 295,
            "scan_rate_V_s": 5, "hysteresis_direction": "none (synthetic)",
        },
        "reported": {"quantity": "mobility", "value_cm2_Vs": mu,
                     "method": "synthetic forward anchor"},
        "curves": {"transfer_linear": {"vg_V": vg.tolist(), "ids_A": ids.tolist()}},
        "analysis_options": {
            "gca_valid": True, "carrier_type": "hole", "threshold_V": VTH_V,
            "fit_range_V": [float(vg.min()), float(vg.max())],
        },
    })
    return record


def quadratic_2p(record_id, linear, quadratic, refs_overdrive, overdrive=None):
    """Forward conductance G(x)=intercept+linear*x+quadratic*x^2, x=overdrive.

    The expected least-squares slope is calculated analytically from moments
    of the explicit x grid. Reference points are sampled grid points, so their
    secant is linear + sum(refs_overdrive)*quadratic without interpolation.
    """
    if overdrive is None:
        overdrive = [10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0]
    ov = np.asarray(overdrive, dtype=float)
    record = base_2p(record_id, ov)
    conductance = 1e-10 + linear * ov + quadratic * ov**2
    vds = record["measurement"]["bias"]["drain_V"]
    record["curves"]["transfer_linear"]["ids_A"] = (vds * conductance).tolist()
    record["analysis_options"]["r_refs_V"] = [-max(refs_overdrive), -min(refs_overdrive)]
    centered = ov - ov.mean()
    quadratic_slope = 2.0 * ov.mean() + float(np.sum(centered**3) / np.sum(centered**2))
    fit_slope = linear + quadratic_slope * quadratic
    secant = linear + sum(refs_overdrive) * quadratic
    scale = L_CM / (W_CM * CI_F_CM2)
    record["reported"]["value_cm2_Vs"] = scale * abs(secant)
    return record, {
        "mu_fit": scale * abs(fit_slope),
        "mu_effective": scale * abs(secant),
        "reliability": abs(secant / fit_slope),
    }


def forward_4pp(overdrive, vds, mu):
    """Contact-free GCA current and two internal potentials, p-type signs."""
    ov = np.maximum(np.asarray(overdrive, dtype=float), 0.0)
    current = (W_CM / L_CM) * CI_F_CM2 * mu * (
        ov * abs(vds) - 0.5 * vds**2
    )

    def drop(position):
        discriminant = ov**2 - 2.0 * current * position / (W_CM * CI_F_CM2 * mu)
        return ov - np.sqrt(np.maximum(discriminant, 0.0))

    p1 = -drop(PROBE_DRAIN_CM)
    p2 = -drop(PROBE_SOURCE_CM)
    return -current, p1, p2


def base_4pp(record_id="boundary_4pp", overdrive=None, vds=-0.3, mu=2.5):
    if overdrive is None:
        overdrive = np.array([10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0])
    ov = np.asarray(overdrive, dtype=float)
    vg = -ov
    ids, p1, p2 = forward_4pp(ov, vds, mu)
    record = base_2p(record_id, ov, vds, mu)
    record["device"]["probe_distance_cm"] = D4P_CM
    record["measurement"]["technique"] = "fet_4pp"
    record["curves"] = {
        "transfer_4pp": {
            "vg_V": vg.tolist(), "ids_A": ids.tolist(),
            "vp1_V": p1.tolist(), "vp2_V": p2.tolist(),
            "probe_saturation": [False] * len(vg),
        }
    }
    return record


def combined(record_id="boundary_combined", mu_2p=1.25, mu_4pp=2.5):
    record = base_4pp(record_id, mu=mu_4pp)
    ov = np.array([10.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0])
    ids_2p = forward_2p(ov, -0.3, mu_2p)
    record["curves"]["transfer_linear"] = {
        "vg_V": (-ov).tolist(), "ids_A": ids_2p.tolist(),
    }
    record["reported"]["value_cm2_Vs"] = mu_4pp
    return record


def case(case_id, bucket, record, expected, reason, anchor="explicit record boundary"):
    item = {
        "case_id": case_id, "bucket": bucket, "record": record,
        "expected": {"recommendation": "withheld", **expected},
        "reason": reason, "anchor": anchor,
    }
    return item


def eligible(case_id, bucket, record, value, estimate_id, verdict="PASS", **extra):
    expected = {
        "recommendation": "eligible", "verdict": verdict,
        "corrected_id": estimate_id, "corrected_value": value,
        "corrected_unit": "cm2_Vs", **extra,
    }
    return case(case_id, bucket, record, expected,
                "A valid forward-generated estimate must remain eligible.",
                "Analytic forward-generated mobility anchor.")


def withheld(case_id, bucket, record, verdict, **extra):
    return case(case_id, bucket, record, {"verdict": verdict, **extra},
                "Unsupported, invalid, or inapplicable input must not be certified.")


def valid_and_reliability_cases():
    result = []
    record = base_2p("2p_constant_mu")
    result.append(eligible(
        "2p_constant_mu", "valid_2p_reliability", record, 1.75, "fet.2p_effective",
        estimate_eligibility={"fet.2p_linear_apparent": False, "fet.2p_effective": True},
        estimate_values={"fet.2p_linear_apparent": 1.75, "fet.2p_effective": 1.75},
        extracted={"r_lin": 1.0, "mu_lin_fit": 1.75, "mu_eff_lin": 1.75},
        check_flags={"fet.reliability_factor": "OK"},
    ))
    for case_id, linear, quadratic, refs, verdict, flag in (
        # The forward value is mathematically 0.8; floating-point fitting can
        # put it one ulp below, which must remain a conservative WARN.
        ("reliability_r080_exact", 5e-10, 1e-11, [10.0, 20.0], "CAUTION", "WARN"),
        ("reliability_r080_minus", 5e-10, 1.0000001e-11, [10.0, 20.0], "CAUTION", "WARN"),
    ):
        record, anchor = quadratic_2p(case_id, linear, quadratic, refs)
        result.append(eligible(
            case_id, "valid_2p_reliability", record, anchor["mu_effective"],
            "fet.2p_effective", verdict=verdict,
            extracted={"r_lin": anchor["reliability"], "mu_lin_fit": anchor["mu_fit"],
                       "mu_eff_lin": anchor["mu_effective"]},
            check_flags={"fet.reliability_factor": flag},
        ))
    record, anchor = quadratic_2p(
        "reliability_low", 5e-10, 1e-10, [10.0, 11.0],
        overdrive=[10.0, 11.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0],
    )
    result.append(eligible(
        "reliability_low", "valid_2p_reliability", record, anchor["mu_effective"],
        "fet.2p_effective", verdict="UNRELIABLE",
        extracted={"r_lin": anchor["reliability"], "mu_lin_fit": anchor["mu_fit"],
                   "mu_eff_lin": anchor["mu_effective"]},
        check_flags={"fet.reliability_factor": "FAIL"},
    ))
    return result


def deep_linear_cases():
    result = []
    for case_id, overdrive, expected_range in (
        ("deep_linear_exact_ratio", [20.0, 25.0, 30.0, 35.0, 40.0], [-40.0, -25.0]),
        ("deep_linear_just_inside", [20.000001, 25.0, 30.0, 35.0, 40.0], [-40.0, -20.000001]),
    ):
        record = base_2p(case_id, overdrive, vds=-1.0)
        result.append(eligible(
            case_id, "deep_linear_mid_bias", record, 1.75, "fet.2p_effective",
            extracted={"fit_range_lin": expected_range},
            check_flags={"fet.deep_linear": "OK"},
        ))
    record = base_2p("mid_bias_no_valid_points", [10.0, 20.0, 30.0, 40.0], vds=-3.0)
    result.append(withheld(
        "mid_bias_no_valid_points", "deep_linear_mid_bias", record, "UNRELIABLE",
        check_flags={"fet.deep_linear": "FAIL"}, estimate_eligibility={},
    ))
    record = base_2p("deep_linear_only_two_valid", [10.0, 20.0, 21.0, 22.0], vds=-1.0)
    result.append(withheld(
        "deep_linear_only_two_valid", "deep_linear_mid_bias", record, "INSUFFICIENT DATA",
        check_flags={"fet.deep_linear": "OK", "fet.valid_points_lin": "NOTE"},
    ))
    record = base_2p("deep_linear_custom_ratio", [5.0, 10.0, 20.0, 30.0], vds=-1.0)
    record["analysis_options"]["deep_linear_ratio"] = 0.2
    result.append(eligible(
        "deep_linear_custom_ratio", "deep_linear_mid_bias", record, 1.75, "fet.2p_effective",
        extracted={"fit_range_lin": [-30.0, -10.0]},
        check_flags={"fet.deep_linear": "OK"},
    ))
    return result


def applicability_cases():
    result = []
    record = base_2p("gca_false")
    record["analysis_options"]["gca_valid"] = False
    result.append(withheld(
        "gca_false", "gca_applicability", record, "NOT APPLICABLE",
        applicability="NOT_APPLICABLE", estimate_eligibility={},
    ))
    record = base_2p("gca_unknown_candidates_ineligible")
    record["analysis_options"].pop("gca_valid")
    result.append(withheld(
        "gca_unknown_candidates_ineligible", "gca_applicability", record, "INSUFFICIENT DATA",
        applicability="UNKNOWN",
        estimate_eligibility={"fet.2p_linear_apparent": False, "fet.2p_effective": False},
        estimate_values={"fet.2p_linear_apparent": 1.75, "fet.2p_effective": 1.75},
    ))
    record = base_2p("gca_nonboolean")
    record["analysis_options"]["gca_valid"] = "yes"
    result.append(withheld(
        "gca_nonboolean", "gca_applicability", record, "INVALID DATA",
        input_validity="INVALID", estimate_eligibility={},
    ))
    record = base_2p("unsupported_technique")
    record["measurement"]["technique"] = "oect"
    result.append(withheld(
        "unsupported_technique", "gca_applicability", record, "NOT APPLICABLE",
        applicability="NOT_APPLICABLE", estimate_eligibility={},
    ))
    return result


def input_and_unit_cases():
    result = []
    record = base_2p("missing_capacitance")
    record["device"].pop("gate_capacitance_F_cm2")
    result.append(withheld(
        "missing_capacitance", "input_units", record, "INSUFFICIENT DATA",
        input_validity="MISSING", estimate_eligibility={},
    ))
    record = base_2p("zero_drain_bias")
    record["measurement"]["bias"]["drain_V"] = 0.0
    result.append(withheld("zero_drain_bias", "input_units", record, "INVALID DATA",
                           input_validity="INVALID"))
    record = base_2p("nonfinite_current")
    record["curves"]["transfer_linear"]["ids_A"][2] = float("nan")
    result.append(withheld("nonfinite_current", "input_units", record, "INVALID DATA",
                           input_validity="INVALID"))
    record = base_4pp("probe_distance_exceeds_length")
    record["device"]["probe_distance_cm"] = 0.07
    result.append(withheld("probe_distance_exceeds_length", "input_units", record,
                           "INVALID DATA", input_validity="INVALID"))
    record = base_2p("deep_linear_ratio_not_fraction")
    record["analysis_options"]["deep_linear_ratio"] = 1.0
    result.append(withheld("deep_linear_ratio_not_fraction", "input_units", record,
                           "INVALID DATA", input_validity="INVALID"))

    legacy = base_2p("legacy_explicit_cm_aliases")
    legacy["device"] = {"L_cm": L_CM, "W_cm": W_CM, "Ci_F_cm2": CI_F_CM2}
    legacy["measurement"]["vds_V"] = legacy["measurement"].pop("bias")["drain_V"]
    curve = legacy["curves"].pop("transfer_linear")
    legacy["curves"]["transfer_lin"] = curve
    options = legacy.pop("analysis_options")
    legacy["options"] = {
        "gca_valid": True, "carrier_type": "hole", "vth_V": options["threshold_V"],
        "fit_range_lin": options["fit_range_V"],
    }
    result.append(eligible("legacy_explicit_cm_aliases", "input_units", legacy, 1.75,
                           "fet.2p_effective"))

    scaled = base_2p("scaled_cm_geometry", length=0.006, width=0.0012)
    result.append(eligible("scaled_cm_geometry", "input_units", scaled, 1.75,
                           "fet.2p_effective"))
    return result


def gated_4pp_cases():
    result = []
    record = base_4pp("4pp_forward_constant_mu")
    result.append(eligible(
        "4pp_forward_constant_mu", "gated_4pp", record, 2.5, "fet.4pp_hofstein",
        extracted={"mu_4pp_hofstein_median": 2.5},
        check_flags={"fet.probe_window": "OK", "fet.probe_saturation": "OK"},
        check_values={"fet.probe_window": {"valid_points": 7, "total_points": 7}},
    ))
    record = base_4pp("4pp_partial_probe_saturation")
    record["curves"]["transfer_4pp"]["probe_saturation"][:2] = [True, True]
    result.append(eligible(
        "4pp_partial_probe_saturation", "gated_4pp", record, 2.5, "fet.4pp_hofstein",
        verdict="UNRELIABLE",
        check_flags={"fet.probe_window": "OK", "fet.probe_saturation": "FAIL"},
        check_values={"fet.probe_window": {"valid_points": 5, "total_points": 7}},
    ))
    record = base_4pp("4pp_equal_probe_potentials")
    curve = record["curves"]["transfer_4pp"]
    curve["vp1_V"] = list(curve["vp2_V"])
    result.append(withheld(
        "4pp_equal_probe_potentials", "gated_4pp", record, "UNRELIABLE",
        check_flags={"fet.probe_window": "FAIL"},
        check_values={"fet.probe_window": {"valid_points": 0}}, estimate_eligibility={},
    ))
    record = base_4pp("4pp_probe_outside_drain")
    record["curves"]["transfer_4pp"]["vp1_V"] = [-0.45] * 7
    result.append(withheld(
        "4pp_probe_outside_drain", "gated_4pp", record, "UNRELIABLE",
        check_values={"fet.probe_window": {"valid_points": 0}}, estimate_eligibility={},
    ))
    record = base_4pp("4pp_nonboolean_saturation")
    record["curves"]["transfer_4pp"]["probe_saturation"] = [0] * 7
    result.append(withheld("4pp_nonboolean_saturation", "gated_4pp", record,
                           "INVALID DATA", input_validity="INVALID"))

    record = base_4pp("4pp_field_exact_limit")
    record["analysis_options"]["pinchoff_field_V_mm"] = 0.5
    result.append(withheld(
        "4pp_field_exact_limit", "gated_4pp", record, "UNRELIABLE",
        check_flags={"fet.reference_field": "WARN", "fet.probe_window": "FAIL"},
        check_values={"fet.reference_field": 0.5, "fet.probe_window": {"valid_points": 0}},
    ))
    record = base_4pp("4pp_field_just_inside")
    record["analysis_options"]["pinchoff_field_V_mm"] = 0.500001
    result.append(eligible(
        "4pp_field_just_inside", "gated_4pp", record, 2.5, "fet.4pp_hofstein",
        check_flags={"fet.reference_field": "OK"},
        check_values={"fet.reference_field": 0.5},
    ))
    record = base_4pp("4pp_min_overdrive_inclusive")
    record["analysis_options"]["min_overdrive_V"] = 30.0
    result.append(eligible(
        "4pp_min_overdrive_inclusive", "gated_4pp", record, 2.5, "fet.4pp_hofstein",
        check_values={"fet.probe_window": {"valid_points": 3}},
    ))
    record = base_4pp("4pp_min_overdrive_too_few")
    record["analysis_options"]["min_overdrive_V"] = 35.0
    result.append(withheld(
        "4pp_min_overdrive_too_few", "gated_4pp", record, "UNRELIABLE",
        check_flags={"fet.probe_window": "FAIL"},
        check_values={"fet.probe_window": {"valid_points": 2}},
    ))
    record = base_4pp("4pp_missing_saturation_evidence")
    record["curves"]["transfer_4pp"].pop("probe_saturation")
    result.append(eligible(
        "4pp_missing_saturation_evidence", "gated_4pp", record, 2.5, "fet.4pp_hofstein",
        verdict="CAUTION", check_flags={"fet.probe_saturation": "NOTE"},
    ))
    return result


def eligibility_cases():
    result = []
    all_estimates = {
        "fet.2p_linear_apparent": False, "fet.2p_effective": True,
        "fet.4pp_hofstein": True,
    }
    all_values = {
        "fet.2p_linear_apparent": 1.25, "fet.2p_effective": 1.25,
        "fet.4pp_hofstein": 2.5,
    }
    record = combined("multiple_estimates_prefer_4pp")
    result.append(eligible(
        "multiple_estimates_prefer_4pp", "estimate_eligibility", record, 2.5,
        "fet.4pp_hofstein", estimate_eligibility=all_estimates, estimate_values=all_values,
    ))
    record = combined("failed_4pp_falls_back_to_2p")
    curve = record["curves"]["transfer_4pp"]
    curve["vp1_V"] = list(curve["vp2_V"])
    result.append(eligible(
        "failed_4pp_falls_back_to_2p", "estimate_eligibility", record, 1.25,
        "fet.2p_effective", verdict="UNRELIABLE",
        estimate_eligibility={"fet.2p_linear_apparent": False, "fet.2p_effective": True},
        check_flags={"fet.probe_window": "FAIL"},
    ))
    record = combined("unknown_gca_all_estimates_ineligible")
    record["analysis_options"].pop("gca_valid")
    result.append(withheld(
        "unknown_gca_all_estimates_ineligible", "estimate_eligibility", record,
        "INSUFFICIENT DATA", applicability="UNKNOWN",
        estimate_eligibility={key: False for key in all_estimates}, estimate_values=all_values,
    ))
    record = combined("invalid_bias_series_revokes_eligibility")
    record["bias_series"] = {"field_V_mm": [0.1, 0.2], "mobility_cm2_Vs": [1.25]}
    result.append(withheld(
        "invalid_bias_series_revokes_eligibility", "estimate_eligibility", record,
        "INVALID DATA", input_validity="INVALID",
        estimate_eligibility={"fet.2p_linear_apparent": False, "fet.2p_effective": False},
        estimate_values={"fet.2p_linear_apparent": 1.25, "fet.2p_effective": 1.25},
    ))
    record = combined("matched_constant_bias_series")
    record["bias_series"] = {"field_V_mm": [0.1, 0.2, 0.3],
                             "mobility_cm2_Vs": [1.25, 1.25, 1.25]}
    result.append(eligible(
        "matched_constant_bias_series", "estimate_eligibility", record, 2.5,
        "fet.4pp_hofstein", check_flags={"fet.bias_dependence": "OK"},
    ))
    record = combined("matched_trending_bias_series")
    record["bias_series"] = {"field_V_mm": [0.1, 0.2, 0.3],
                             "mobility_cm2_Vs": [1.0, 2.0, 3.0]}
    result.append(eligible(
        "matched_trending_bias_series", "estimate_eligibility", record, 2.5,
        "fet.4pp_hofstein", verdict="UNRELIABLE",
        check_flags={"fet.bias_dependence": "FAIL"}, estimate_eligibility=all_estimates,
    ))
    return result


def build_cases():
    cases = (valid_and_reliability_cases() + deep_linear_cases() + applicability_cases()
             + input_and_unit_cases() + gated_4pp_cases() + eligibility_cases())
    ids = [item["case_id"] for item in cases]
    if len(ids) != len(set(ids)):
        raise AssertionError("Boundary case IDs must be unique")
    if {item["bucket"] for item in cases} != set(BUCKETS):
        raise AssertionError("All declared boundary buckets must be populated")
    return cases


def _selected(mapping, keys):
    return {key: mapping.get(key) for key in keys}


def _actual_outcome(report, expected):
    corrected = report.get("corrected")
    estimates = {item["estimate_id"]: item for item in report.get("estimates", [])}
    checks = {item["id"]: item for item in report.get("checks", [])}
    expected_extracted = expected.get("extracted", {})
    expected_checks = expected.get("check_flags", {})
    expected_values = expected.get("check_values", {})
    return {
        "recommendation": "eligible" if corrected is not None else "withheld",
        "verdict": report["verdict"],
        "input_validity": report["input_validity"],
        "applicability": report["applicability"],
        "corrected_id": corrected.get("estimate_id") if corrected else None,
        "corrected_value": corrected.get("value") if corrected else None,
        "corrected_unit": corrected.get("unit") if corrected else None,
        "estimate_eligibility": {key: item["eligible"] for key, item in estimates.items()},
        "estimate_values": {key: item["value"] for key, item in estimates.items()},
        "check_flags": {key: checks.get(key, {}).get("flag") for key in expected_checks},
        "check_values": {key: checks.get(key, {}).get("value") for key in expected_values},
        "extracted": _selected(report.get("extracted", {}), expected_extracted),
    }


def _compare(expected, actual, path=""):
    """Return expected-subset mismatches, tagging numeric leaves separately."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [(path, "outcome", expected, actual)]
        mismatches = []
        for key, value in expected.items():
            mismatches.extend(_compare(value, actual.get(key), f"{path}.{key}" if path else key))
        return mismatches
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return [(path, "outcome", expected, actual)]
        mismatches = []
        for index, (left, right) in enumerate(zip(expected, actual)):
            mismatches.extend(_compare(left, right, f"{path}[{index}]"))
        return mismatches
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        numeric = (isinstance(actual, (int, float)) and not isinstance(actual, bool)
                   and math.isfinite(actual)
                   and math.isclose(actual, expected, rel_tol=REL_TOL, abs_tol=ABS_TOL))
        return [] if numeric else [(path, "numeric", expected, actual)]
    return [] if actual == expected else [(path, "outcome", expected, actual)]


def canonical(value):
    """Round floats for cross-platform replay checks without hiding regressions."""
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in value.items()}
    if isinstance(value, list):
        return [canonical(item) for item in value]
    if isinstance(value, float):
        return float(format(value, ".12g"))
    return value


def evaluate():
    details = []
    for item in build_cases():
        report = assess_record(copy.deepcopy(item["record"]))
        validate_report(report)
        json.dumps(report, allow_nan=False)
        expected = item["expected"]
        actual = _actual_outcome(report, expected)
        mismatches = _compare(expected, actual)
        false_acceptance = (
            expected["recommendation"] == "withheld" and actual["recommendation"] == "eligible"
        ) or any(
            wanted is False and actual["estimate_eligibility"].get(key) is True
            for key, wanted in expected.get("estimate_eligibility", {}).items()
        )
        false_refusal = (
            expected["recommendation"] == "eligible" and actual["recommendation"] != "eligible"
        ) or any(
            wanted is True and actual["estimate_eligibility"].get(key) is not True
            for key, wanted in expected.get("estimate_eligibility", {}).items()
        )
        numeric_regression = any(kind == "numeric" for _, kind, _, _ in mismatches)
        details.append({
            "case_id": item["case_id"], "bucket": item["bucket"],
            "expected": expected, "actual": actual,
            "passed": not mismatches,
            "false_acceptance": false_acceptance, "false_refusal": false_refusal,
            "numeric_regression": numeric_regression,
            "mismatches": [
                {"path": path, "kind": kind, "expected": wanted, "actual": observed}
                for path, kind, wanted, observed in mismatches
            ],
            "reason": item["reason"], "anchor": item["anchor"],
        })
    summary = {
        "total": len(details),
        "passed": sum(item["passed"] for item in details),
        "failed": sum(not item["passed"] for item in details),
        "false_acceptance": sum(item["false_acceptance"] for item in details),
        "false_refusal": sum(item["false_refusal"] for item in details),
        "numeric_regressions": sum(item["numeric_regression"] for item in details),
        "by_bucket": {
            bucket: {
                "total": sum(item["bucket"] == bucket for item in details),
                "passed": sum(item["bucket"] == bucket and item["passed"] for item in details),
            }
            for bucket in BUCKETS
        },
    }
    return {
        "suite": "fetcheck-boundary-v1",
        "evaluation_type": "deterministic_synthetic_implementation_test",
        "synthetic": True,
        "independent_scientific_validation": False,
        "numeric_tolerance": {"relative": REL_TOL, "absolute": ABS_TOL},
        "summary": summary,
        "cases": details,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="compare with committed scores instead of rewriting them")
    args = parser.parse_args(argv)
    results = evaluate()
    if args.check:
        if (not OUTPUT.is_file() or
                canonical(json.loads(OUTPUT.read_text(encoding="utf-8"))) != canonical(results)):
            raise SystemExit("Committed boundary_scores.json is stale or missing")
    else:
        OUTPUT.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n",
                          encoding="utf-8")
    print(json.dumps(results["summary"], indent=2))
    if results["summary"]["failed"]:
        failed = [item["case_id"] for item in results["cases"] if not item["passed"]]
        raise SystemExit("Boundary evaluation failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
