"""Evidence-gated database admission derived from existing FETCheck reports.

This module is additive and deliberately is not wired into ``record.py``.
:func:`assess_admission` returns six independent dimensions;
:func:`with_admission` returns a deep copy of the original report with those
fields, an ``admission`` block and the reported-value assessment added.  No
legacy report field, estimate, check or verdict is removed or rewritten.

Default decision policy (all thresholds/status mappings are configurable)
-------------------------------------------------------------------------
1. INVALID input, a non-applicable/failed model, or any non-reported-consistency
   FAIL rejects the record.  Extraction, current/drain polarity and probe gates
   therefore revoke database admission rather than merely adding a warning.
2. Missing fundamental input, unknown model applicability, or no eligible
   recommended estimate gives INSUFFICIENT_EVIDENCE.
3. A supplied reported value with missing/ambiguous method or comparability
   gives REVIEW_REQUIRED.  Missing or invalid precision/uncertainty evidence
   also gives REVIEW_REQUIRED; absent uncertainty is never treated as zero.
4. A significant reported/extracted discrepancy is kept in its own dimension
   and normally gives CONDITIONAL, not REJECTED: it does not silently overturn
   an independently valid extraction.
5. Remaining CAUTION/WARN/required-NOTE evidence gives CONDITIONAL.  PASS with
   valid applicable input, an eligible recommendation and complete uncertainty
   evidence gives ACCEPTED.  A record with no reported mobility does not need
   a reported-value comparison.

The five ``database_eligibility`` values are exactly ACCEPTED, CONDITIONAL,
REVIEW_REQUIRED, REJECTED and INSUFFICIENT_EVIDENCE.  Other dimensions use
their own documented vocabularies so that applicability and uncertainty are
not collapsed into the database decision.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, fields
from typing import Any, Mapping, Optional, Tuple

from .reported import (
    _normalise,
    _standard_uncertainty,
    compare_reported_mobility,
)


ADMISSION_RULE_VERSION = "1.0.0"
DATABASE_STATUSES = (
    "ACCEPTED", "CONDITIONAL", "REVIEW_REQUIRED", "REJECTED",
    "INSUFFICIENT_EVIDENCE",
)
DIMENSION_FIELDS = (
    "measurement_reliability",
    "model_applicability",
    "extraction_validity",
    "reported_value_consistency",
    "uncertainty_assessment",
    "database_eligibility",
)


@dataclass(frozen=True)
class AdmissionPolicy:
    """Configurable admission policy; defaults are conservative assumptions.

    ``caution_status`` and ``discrepancy_status`` may be changed for a database
    with a different curation workflow, but must remain one of the five public
    database statuses.  ``require_uncertainty=False`` is available only for a
    workflow that explicitly accepts point values without precision; the
    uncertainty dimension still remains INCOMPLETE.

    ``critical_check_tokens`` identifies extraction/polarity/probe checks for
    the extraction_validity dimension.  Every non-reported-consistency FAIL is
    a hard rejection regardless of this list; the tokens control attribution,
    not whether a failure is ignored.
    """

    caution_status: str = "CONDITIONAL"
    discrepancy_status: str = "CONDITIONAL"
    missing_uncertainty_status: str = "REVIEW_REQUIRED"
    missing_comparability_status: str = "REVIEW_REQUIRED"
    require_uncertainty: bool = True
    critical_check_tokens: Tuple[str, ...] = (
        "extraction", "polarity", "probe", "deep_linear", "valid_points",
        "fit_validity", "curve_identity", "technique_identity",
        "current_trend", "monotonicity", "oscillation", "residual",
    )


DEFAULT_ADMISSION_POLICY = AdmissionPolicy()


def _policy(value: Any) -> AdmissionPolicy:
    if value is None:
        result = DEFAULT_ADMISSION_POLICY
    elif isinstance(value, AdmissionPolicy):
        result = value
    elif isinstance(value, Mapping):
        names = {item.name for item in fields(AdmissionPolicy)}
        unknown = set(value) - names
        if unknown:
            raise ValueError("unknown admission policy fields: " + ", ".join(sorted(unknown)))
        result = AdmissionPolicy(**dict(value))
    else:
        raise TypeError("policy must be AdmissionPolicy, a mapping, or None")
    for name in ("caution_status", "discrepancy_status",
                 "missing_uncertainty_status", "missing_comparability_status"):
        if getattr(result, name) not in DATABASE_STATUSES:
            raise ValueError(name + " must be a valid database status")
    if not isinstance(result.require_uncertainty, bool):
        raise ValueError("require_uncertainty must be true/false")
    object.__setattr__(result, "critical_check_tokens",
                       tuple(_normalise(item) for item in result.critical_check_tokens))
    return result


def _checks(report: Mapping[str, Any]) -> list:
    value = report.get("checks", [])
    return [item for item in value if isinstance(item, Mapping)] if isinstance(value, (list, tuple)) else []


def _check_name(check: Mapping[str, Any]) -> str:
    return _normalise(check.get("id", ""))


def _target(check: Mapping[str, Any]) -> str:
    return _normalise(check.get("target", ""))


def _flag(check: Mapping[str, Any]) -> str:
    return str(check.get("flag", "NOTE")).upper()


def _required_note(check: Mapping[str, Any]) -> bool:
    return _flag(check) == "NOTE" and check.get("required", True) is not False


def _is_reported_consistency_check(check: Mapping[str, Any]) -> bool:
    name, target = _check_name(check), _target(check)
    return (target == "reported_value_consistency" or
            "reported" in name and ("consist" in name or "discrep" in name or "compar" in name))


def _is_critical(check: Mapping[str, Any], policy: AdmissionPolicy) -> bool:
    name = _check_name(check) + "_" + _target(check)
    return any(token in name for token in policy.critical_check_tokens)


def _is_precision_check(check: Mapping[str, Any]) -> bool:
    name = _check_name(check) + "_" + _target(check)
    return any(token in name for token in
               ("uncertainty", "precision", "resolution", "noise", "snr"))


def _is_model_check(check: Mapping[str, Any]) -> bool:
    return _target(check) == "model_applicability" or _check_name(check).endswith("_gca")


def _is_input_check(check: Mapping[str, Any]) -> bool:
    return _target(check) == "input"


def _append(reasons: dict, key: str, message: str) -> None:
    if message not in reasons[key]:
        reasons[key].append(message)


def _selected_estimate(report: Mapping[str, Any]) -> Tuple[Optional[Mapping[str, Any]], list]:
    reasons = []
    estimates = [item for item in report.get("estimates", [])
                 if isinstance(item, Mapping)] if isinstance(report.get("estimates", []), (list, tuple)) else []
    selected_id = report.get("recommended_estimate_id")
    if selected_id is None:
        reasons.append("No recommended_estimate_id is present.")
        return None, reasons
    selected = [item for item in estimates if item.get("estimate_id") == selected_id]
    if len(selected) != 1:
        reasons.append("The recommended_estimate_id does not identify exactly one estimate.")
        return None, reasons
    if selected[0].get("eligible") is not True:
        reasons.append("The recommended estimate is not eligible.")
        return None, reasons
    return selected[0], reasons


def _measurement_dimension(report: Mapping[str, Any], checks: list,
                           reasons: dict) -> str:
    relevant = [c for c in checks if not _is_reported_consistency_check(c)
                and not _is_model_check(c) and not _is_input_check(c)]
    failed = [c for c in relevant if _flag(c) == "FAIL"]
    warned = [c for c in relevant if _flag(c) == "WARN"]
    incomplete = [c for c in relevant if _flag(c) == "NOTE" and
                  any(token in (_check_name(c) + "_" + _target(c)) for token in
                      ("reporting", "reliability", "measurement", "geometry",
                       "hysteresis", "scan_rate", "sweep_rate", "leakage",
                       "current_resolution", "probe_saturation", "probe_loading",
                       "bias_dependence"))]
    for check in failed:
        _append(reasons, "measurement_reliability", "FAIL: " + str(check.get("id")))
    for check in warned:
        _append(reasons, "measurement_reliability", "WARN: " + str(check.get("id")))
    for check in incomplete:
        _append(reasons, "measurement_reliability", "Required evidence missing: " + str(check.get("id")))
    if failed:
        return "UNRELIABLE"
    if warned:
        return "CAUTION"
    if incomplete:
        return "INSUFFICIENT_EVIDENCE"
    if report.get("verdict") == "CAUTION":
        return "CAUTION"
    if report.get("verdict") == "PASS":
        _append(reasons, "measurement_reliability", "No measurement-reliability FAIL/WARN or missing required reliability evidence.")
        return "PASS"
    return "INSUFFICIENT_EVIDENCE"


def _model_dimension(report: Mapping[str, Any], checks: list, reasons: dict) -> str:
    model_checks = [c for c in checks if _is_model_check(c)]
    failed = [c for c in model_checks if _flag(c) == "FAIL"]
    unresolved = [c for c in model_checks if _flag(c) == "WARN" or _required_note(c)]
    for check in failed:
        _append(reasons, "model_applicability", "Failed model gate: " + str(check.get("id")))
    for check in unresolved:
        _append(reasons, "model_applicability", "Unresolved model evidence: " + str(check.get("id")))
    applicability = report.get("applicability")
    if applicability == "NOT_APPLICABLE" or failed:
        return "NOT_APPLICABLE"
    if applicability != "APPLICABLE" or unresolved:
        return "UNKNOWN"
    _append(reasons, "model_applicability", "Existing applicability is APPLICABLE and no model gate failed.")
    return "APPLICABLE"


def _extraction_dimension(report: Mapping[str, Any], checks: list,
                          selected: Optional[Mapping[str, Any]],
                          policy: AdmissionPolicy, reasons: dict) -> str:
    critical = [c for c in checks if _is_critical(c, policy)
                and not _is_reported_consistency_check(c)]
    failed = [c for c in critical if _flag(c) == "FAIL"]
    failed += [c for c in checks if _flag(c) == "FAIL" and
               _target(c) in ("extraction", "extraction_validity", "extraction_method")
               and c not in failed and not _is_reported_consistency_check(c)]
    warned = [c for c in critical if _flag(c) == "WARN"]
    incomplete = [c for c in critical if _required_note(c)]
    for check in failed:
        _append(reasons, "extraction_validity", "Failed extraction/polarity/probe gate: " + str(check.get("id")))
    for check in warned:
        _append(reasons, "extraction_validity", "Extraction warning: " + str(check.get("id")))
    for check in incomplete:
        _append(reasons, "extraction_validity", "Extraction evidence incomplete: " + str(check.get("id")))
    if report.get("input_validity") == "INVALID" or failed:
        return "INVALID"
    if report.get("input_validity") != "VALID" or selected is None:
        return "INSUFFICIENT_EVIDENCE"
    if warned or incomplete:
        return "CAUTION"
    _append(reasons, "extraction_validity", "An eligible recommendation exists and no extraction gate failed.")
    return "VALID"


def _uncertainty_dimension(report: Mapping[str, Any], checks: list,
                           selected: Optional[Mapping[str, Any]],
                           comparison: Mapping[str, Any], reasons: dict) -> str:
    if selected is None:
        _append(reasons, "uncertainty_assessment", "No eligible selected estimate has assessable precision.")
        return "INCOMPLETE"
    _, estimate_state = _standard_uncertainty(selected)
    states = [estimate_state]
    if estimate_state != "COMPLETE":
        _append(reasons, "uncertainty_assessment",
                "The selected independent estimate lacks a valid one-standard uncertainty.")
    if comparison.get("status") in ("PASS", "FAIL"):
        states.append(comparison.get("uncertainty_status", "INCOMPLETE"))
        if comparison.get("uncertainty_status") != "COMPLETE":
            _append(reasons, "uncertainty_assessment",
                    "The comparable reported/extracted pair lacks complete one-standard uncertainties.")
    for check in checks:
        if not _is_precision_check(check):
            continue
        if _flag(check) == "FAIL":
            states.append("INVALID")
            _append(reasons, "uncertainty_assessment", "Failed precision/resolution gate: " + str(check.get("id")))
        elif _flag(check) == "WARN" or _flag(check) == "NOTE":
            states.append("INCOMPLETE")
            _append(reasons, "uncertainty_assessment", "Precision/resolution evidence incomplete: " + str(check.get("id")))
    if "INVALID" in states:
        return "INVALID"
    if all(state == "COMPLETE" for state in states):
        _append(reasons, "uncertainty_assessment", "Required one-standard uncertainty evidence is complete.")
        return "COMPLETE"
    return "INCOMPLETE"


def assess_admission(report: Mapping[str, Any],
                     comparison: Optional[Mapping[str, Any]] = None,
                     *, policy: Any = None,
                     comparison_policy: Any = None) -> dict:
    """Derive independent quality dimensions and a database admission status.

    ``comparison`` can be a precomputed result from
    :func:`fetcheck.reported.compare_reported_mobility`; otherwise it is
    computed using ``comparison_policy``.  The report is never mutated.

    Dimension vocabularies are:

    - measurement_reliability: PASS, CAUTION, UNRELIABLE, INSUFFICIENT_EVIDENCE;
    - model_applicability: APPLICABLE, UNKNOWN, NOT_APPLICABLE;
    - extraction_validity: VALID, CAUTION, INVALID, INSUFFICIENT_EVIDENCE;
    - reported_value_consistency: CONSISTENT, DISCREPANT, NOT_EVALUABLE,
      NOT_APPLICABLE;
    - uncertainty_assessment: COMPLETE, INCOMPLETE, INVALID;
    - database_eligibility: one of :data:`DATABASE_STATUSES`.
    """
    if not isinstance(report, Mapping):
        raise TypeError("report must be a mapping")
    config = _policy(policy)
    if comparison is None:
        comparison = compare_reported_mobility(report, policy=comparison_policy)
    if not isinstance(comparison, Mapping):
        raise TypeError("comparison must be a comparison result mapping")
    checks = _checks(report)
    reasons = {name: [] for name in DIMENSION_FIELDS}
    selected, selection_reasons = _selected_estimate(report)

    measurement = _measurement_dimension(report, checks, reasons)
    model = _model_dimension(report, checks, reasons)
    extraction = _extraction_dimension(report, checks, selected, config, reasons)
    reported_consistency = comparison.get("consistency", {
        "PASS": "CONSISTENT", "FAIL": "DISCREPANT",
        "NOT_EVALUABLE": "NOT_EVALUABLE", "NOT_APPLICABLE": "NOT_APPLICABLE",
    }.get(comparison.get("status"), "NOT_EVALUABLE"))
    if reported_consistency not in ("CONSISTENT", "DISCREPANT", "NOT_EVALUABLE", "NOT_APPLICABLE"):
        reported_consistency = "NOT_EVALUABLE"
    uncertainty = _uncertainty_dimension(report, checks, selected, comparison, reasons)

    for reason in comparison.get("comparability_reasons", []):
        _append(reasons, "reported_value_consistency", str(reason))
    for reason in selection_reasons:
        _append(reasons, "extraction_validity", reason)

    # Hard gates are evaluated before missing-evidence and curation states.
    nonreported_failures = [c for c in checks if _flag(c) == "FAIL"
                            and not _is_reported_consistency_check(c)]
    hard_failure = (
        report.get("input_validity") == "INVALID" or
        report.get("verdict") == "INVALID DATA" or
        model == "NOT_APPLICABLE" or extraction == "INVALID" or
        measurement == "UNRELIABLE" or bool(nonreported_failures)
    )
    decision_reasons = []
    review_reasons = []
    if hard_failure:
        database = "REJECTED"
        decision_reasons.extend("Hard validity/reliability gate: " + str(c.get("id"))
                                for c in nonreported_failures)
        if not decision_reasons:
            decision_reasons.append("Input, model, extraction or measurement is invalid/unreliable.")
    else:
        fundamental_insufficient = (
            report.get("input_validity") != "VALID" or
            model == "UNKNOWN" or selected is None or
            not report.get("estimates") or
            report.get("verdict") in ("INSUFFICIENT DATA", "NOT APPLICABLE")
        )
        if fundamental_insufficient:
            database = "INSUFFICIENT_EVIDENCE"
            decision_reasons.append("Fundamental input, applicability or eligible-estimate evidence is insufficient.")
        elif reported_consistency == "NOT_EVALUABLE":
            database = config.missing_comparability_status
            review_reasons.append("A reported value lacks an evaluable method, physical definition or comparable conditions.")
            decision_reasons.extend(review_reasons)
        elif config.require_uncertainty and uncertainty != "COMPLETE":
            database = config.missing_uncertainty_status
            review_reasons.append("Precision/uncertainty evidence is " + uncertainty + ".")
            decision_reasons.extend(review_reasons)
        elif report.get("verdict") == "ERROR":
            database = "REVIEW_REQUIRED"
            review_reasons.append("The source report has an ERROR verdict.")
            decision_reasons.extend(review_reasons)
        elif reported_consistency == "DISCREPANT" or comparison.get("discrepancy_flag") is True:
            database = config.discrepancy_status
            decision_reasons.append("Significant reported/extracted discrepancy retained as a separate flag.")
        elif (report.get("verdict") == "CAUTION" or measurement == "CAUTION" or
              extraction == "CAUTION" or report.get("completeness") == "PARTIAL" or
              any(_flag(c) == "WARN" or _required_note(c)
                  for c in checks if not _is_reported_consistency_check(c))):
            database = config.caution_status
            decision_reasons.append("CAUTION/WARN or required-NOTE evidence remains; admission is conditional.")
        elif (report.get("verdict") == "PASS" and report.get("completeness") == "COMPLETE" and
              model == "APPLICABLE" and extraction == "VALID" and measurement == "PASS" and
              (uncertainty == "COMPLETE" or not config.require_uncertainty)):
            database = "ACCEPTED"
            decision_reasons.append("PASS with applicable, valid, eligible and complete evidence.")
        else:
            database = "INSUFFICIENT_EVIDENCE"
            decision_reasons.append("The evidence does not meet the configured ACCEPTED or CONDITIONAL policy.")

    discrepancy = comparison.get("discrepancy_flag") is True or reported_consistency == "DISCREPANT"
    result = {
        "measurement_reliability": measurement,
        "model_applicability": model,
        "extraction_validity": extraction,
        "reported_value_consistency": reported_consistency,
        "uncertainty_assessment": uncertainty,
        "database_eligibility": database,
        "database_status": database,  # readable compatibility alias
        "discrepancy_flag": discrepancy,
        "review_required": database == "REVIEW_REQUIRED",
        "review_reasons": review_reasons,
        "decision_reasons": decision_reasons,
        "dimension_reasons": reasons,
        "source_verdict": report.get("verdict"),
        "rule_version": ADMISSION_RULE_VERSION,
        "policy": asdict(config),
    }
    # Guard the public state vocabulary even when a custom policy is supplied.
    if result["database_eligibility"] not in DATABASE_STATUSES:
        raise ValueError("invalid database eligibility status")
    return result


def with_admission(report: Mapping[str, Any], *, policy: Any = None,
                   comparison_policy: Any = None) -> dict:
    """Return a deep-copied report enriched with comparison/admission fields.

    Existing keys are retained.  The six dimension fields are also mirrored at
    top level for simple database ingestion, while the full decision rationale
    is stored under ``admission`` and the numeric comparison under
    ``reported_value_assessment``.
    """
    if not isinstance(report, dict):
        raise TypeError("with_admission requires a mutable-dict-shaped report")
    enriched = deepcopy(report)
    comparison = compare_reported_mobility(enriched, policy=comparison_policy)
    admission = assess_admission(enriched, comparison, policy=policy)
    enriched["reported_value_assessment"] = comparison
    enriched["admission"] = admission
    for key in DIMENSION_FIELDS:
        enriched[key] = admission[key]
    return enriched


# Alternative verb for callers that prefer an explicit derivation name.
derive_admission = assess_admission


__all__ = [
    "ADMISSION_RULE_VERSION", "DATABASE_STATUSES", "DIMENSION_FIELDS",
    "AdmissionPolicy", "DEFAULT_ADMISSION_POLICY",
    "assess_admission", "derive_admission", "with_admission",
]
