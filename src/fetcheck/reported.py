"""Conservative comparison of author-reported and extracted FET mobility.

The public entry point is :func:`compare_reported_mobility`.  It consumes an
existing OECheck/FETCheck report and never changes that report or selects a new
recommended estimate.  Apparent, reliability-adjusted effective, four-probe
and contact-corrected mobilities are different comparison categories; in
particular, an effective mobility is never treated as an intrinsic mobility.

Comparability policy
--------------------
``reported.comparable_estimate_id`` is the preferred selector.  It is a
curated assertion that the source value and selected estimate describe the
same measurement conditions.  Explicit condition metadata still wins over
that assertion: contradictory declarations make the comparison NOT_EVALUABLE.
Without an explicit selector, only the clear method declarations listed in
``_EXACT_METHODS`` are mapped, exactly one extracted estimate may match, and
all ``ComparisonPolicy.required_conditions`` must be present and equal on both
sides.  This deliberately rejects method-only guesses when temperature, drain
bias or gate window are unknown.

A numeric comparison uses the canonical unit ``cm2_Vs``.  Consistency requires
either the configured absolute/relative tolerance or, when both one-standard-
uncertainty values are available, the configured combined-uncertainty
criterion.  Missing uncertainty is not converted to zero: the numeric result
can still be reported, but ``review_required`` is true and the uncertainty
status is INCOMPLETE.  A significant difference sets ``discrepancy_flag``
independently of the PASS/FAIL consistency status.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import math
import re
from typing import Any, Mapping, Optional, Tuple


@dataclass(frozen=True)
class ComparisonPolicy:
    """Configurable engineering tolerances, not universal physical constants.

    Parameters
    ----------
    relative_tolerance
        Maximum ``abs(reported - extracted) / extracted`` accepted without
        relying on uncertainty.  The default is 0.20.
    absolute_tolerance
        Absolute tolerance in cm2_Vs, useful near zero.  The default is 0.
    z_threshold
        Multiplier for the quadrature-combined one-standard uncertainty.
    required_conditions
        Condition names required for an inferred (non-explicit-ID) match.
        Supported names are temperature_K, drain_V, gate_V, scan_rate_V_s,
        hysteresis_direction and carrier_type.
    """

    relative_tolerance: float = 0.20
    absolute_tolerance: float = 0.0
    z_threshold: float = 2.0
    required_conditions: Tuple[str, ...] = (
        "temperature_K", "drain_V", "gate_V",
    )


DEFAULT_COMPARISON_POLICY = ComparisonPolicy()

# These are declarations, not free-text guesses.  Common punctuation and case
# variants are normalised before this exact lookup.
_EXACT_METHODS = {
    "2p_linear": "apparent_linear",
    "2p_linear_fit": "apparent_linear",
    "2p_apparent_linear": "apparent_linear",
    "apparent_2p_linear": "apparent_linear",
    "linear": "apparent_linear",
    "linear_fit": "apparent_linear",
    "linear_regime": "apparent_linear",
    "mu_lin": "apparent_linear",
    "2p_saturation": "apparent_saturation",
    "2p_saturation_fit": "apparent_saturation",
    "2p_apparent_saturation": "apparent_saturation",
    "apparent_2p_saturation": "apparent_saturation",
    "saturation": "apparent_saturation",
    "saturation_fit": "apparent_saturation",
    "saturation_regime": "apparent_saturation",
    "mu_sat": "apparent_saturation",
    "effective": "effective",
    "effective_mobility": "effective",
    "2p_effective": "effective",
    "reliability_adjusted": "effective",
    "reliability_adjusted_effective": "effective",
    "reliability_corrected": "effective",
    "r_corrected": "effective",
    "mu_eff": "effective",
    "2p_linear_fit_x_reliability": "effective",
    "4pp": "four_probe",
    "gated_4pp": "four_probe",
    "4pp_hofstein": "four_probe",
    "hofstein": "four_probe",
    "hofstein_heiman": "four_probe",
    "four_point_probe": "four_probe",
    "four_probe": "four_probe",
    "contact_corrected": "contact_corrected",
    "contact_resistance_corrected": "contact_corrected",
    "rc_corrected": "contact_corrected",
    "tlm_corrected": "contact_corrected",
    "2p_contact_corrected": "contact_corrected",
}

_CATEGORY_LABELS = {
    "apparent_linear": "2P linear apparent mobility",
    "apparent_saturation": "2P saturation apparent mobility",
    "effective": "reliability-adjusted effective mobility",
    "four_probe": "gated 4PP mobility",
    "contact_corrected": "contact-corrected mobility",
}

_CONDITION_ALIASES = {
    "temperature_K": ("temperature_K", "temperature"),
    "drain_V": ("drain_V", "vds_V", "bias_drain_V"),
    "gate_V": ("gate_V", "gate_window_V", "fit_range_V", "fit_range"),
    "scan_rate_V_s": ("scan_rate_V_s", "scan_rate"),
    "hysteresis_direction": ("hysteresis_direction", "sweep_direction"),
    "carrier_type": ("carrier_type",),
}


def _normalise(value: Any) -> str:
    text = str(value).strip().lower().replace("μ", "mu").replace("µ", "mu")
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _method_category(method: Any) -> Optional[str]:
    if not isinstance(method, str) or not method.strip():
        return None
    name = _normalise(method)
    if name in _EXACT_METHODS:
        return _EXACT_METHODS[name]
    # Unsupported labels and compound declarations remain ambiguous.  These
    # token rules recognise only explicit, physically distinctive descriptions.
    if "intrinsic" in name:
        return None
    corrected = set()
    if "effective" in name or "reliability_adjusted" in name or "reliability_corrected" in name:
        corrected.add("effective")
    if "contact_corrected" in name or "contact_resistance_corrected" in name or "rc_corrected" in name:
        corrected.add("contact_corrected")
    if "4pp" in name or "four_point_probe" in name or "four_probe" in name:
        corrected.add("four_probe")
    # A correction/probe declaration defines the physical category; the words
    # "2P linear" then describe its input fit rather than a second category.
    if len(corrected) == 1:
        return corrected.pop()
    if len(corrected) > 1:
        return None
    apparent = set()
    if "saturation" in name and ("2p" in name or name.startswith("saturation_")):
        apparent.add("apparent_saturation")
    if "linear" in name and "2p" in name:
        apparent.add("apparent_linear")
    return apparent.pop() if len(apparent) == 1 else None


def _policy(value: Any) -> ComparisonPolicy:
    if value is None:
        result = DEFAULT_COMPARISON_POLICY
    elif isinstance(value, ComparisonPolicy):
        result = value
    elif isinstance(value, Mapping):
        names = {item.name for item in fields(ComparisonPolicy)}
        unknown = set(value) - names
        if unknown:
            raise ValueError("unknown comparison policy fields: " + ", ".join(sorted(unknown)))
        result = ComparisonPolicy(**dict(value))
    else:
        raise TypeError("policy must be ComparisonPolicy, a mapping, or None")
    for name in ("relative_tolerance", "absolute_tolerance", "z_threshold"):
        item = getattr(result, name)
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) or item < 0:
            raise ValueError(name + " must be a finite nonnegative number")
    supported = set(_CONDITION_ALIASES)
    required_conditions = tuple(result.required_conditions)
    object.__setattr__(result, "required_conditions", required_conditions)
    unknown_conditions = set(required_conditions) - supported
    if unknown_conditions:
        raise ValueError("unsupported required conditions: " + ", ".join(sorted(unknown_conditions)))
    return result


def _base_result(status: str, **updates: Any) -> dict:
    result = {
        "status": status,
        "consistency": {
            "PASS": "CONSISTENT",
            "FAIL": "DISCREPANT",
            "NOT_EVALUABLE": "NOT_EVALUABLE",
            "NOT_APPLICABLE": "NOT_APPLICABLE",
        }[status],
        "reported_value": None,
        "extracted_value": None,
        "estimate_id": None,
        "reported_method": None,
        "extracted_method": None,
        "comparison_category": None,
        "reported_to_extracted_ratio": None,
        "ratio": None,
        "absolute_difference": None,
        "relative_difference": None,
        "comparable": None if status == "NOT_APPLICABLE" else False,
        "conditions_comparable": None,
        "comparability_reasons": [],
        "reason_codes": [],
        "reported_standard_uncertainty": None,
        "extracted_standard_uncertainty": None,
        "combined_standard_uncertainty": None,
        "normalized_difference": None,
        "uncertainty_status": "NOT_APPLICABLE" if status == "NOT_APPLICABLE" else "INCOMPLETE",
        "uncertainty_aware": False,
        "consistency_basis": [],
        "discrepancy_flag": False,
        "review_required": status == "NOT_EVALUABLE",
    }
    result.update(updates)
    return result


def _not_evaluable(code: str, reason: str, **updates: Any) -> dict:
    result = _base_result("NOT_EVALUABLE")
    result["reason_codes"] = [code]
    result["comparability_reasons"] = [reason]
    result.update(updates)
    return result


def _reported_value(reported: Mapping[str, Any]) -> Tuple[Optional[float], Optional[dict]]:
    values = [reported[key] for key in ("value_cm2_Vs", "mobility_cm2_Vs")
              if reported.get(key) is not None]
    if not values:
        return None, None
    if len(values) == 2 and values[0] != values[1]:
        return None, _not_evaluable(
            "CONFLICTING_REPORTED_VALUES",
            "value_cm2_Vs and mobility_cm2_Vs disagree.",
        )
    value = values[0]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None, _not_evaluable(
            "INVALID_REPORTED_VALUE",
            "The reported mobility must be a finite nonnegative number.",
        )
    return float(value), None


def _unit(value: Any, default: Optional[str] = None) -> Optional[str]:
    if value is None:
        return default
    name = _normalise(value)
    aliases = {
        "cm2_vs": "cm2_Vs",
        "cm_2_v_s": "cm2_Vs",
        "cm2_v_1_s_1": "cm2_Vs",
        "cm2_v_s": "cm2_Vs",
        "cm2_per_vs": "cm2_Vs",
        "cm2_per_v_s": "cm2_Vs",
    }
    return aliases.get(name, str(value))


def _quantity_kind(value: Any) -> str:
    if value is None:
        return "generic"
    name = _normalise(value)
    if not name or name in ("mobility", "field_effect_mobility", "fet_mobility"):
        return "generic"
    if "intrinsic" in name:
        return "unsupported"
    if "effective" in name or "reliability_adjusted" in name:
        return "effective"
    if "apparent" in name:
        return "apparent"
    if "4pp" in name or "four_probe" in name or "four_point_probe" in name:
        return "four_probe"
    if "contact_corrected" in name or "contact_resistance_corrected" in name:
        return "contact_corrected"
    return "unsupported"


def _definition_matches(category: str, quantity: Any, definition: Any = None) -> bool:
    kinds = [_quantity_kind(value) for value in (quantity, definition) if value is not None]
    if any(kind == "unsupported" for kind in kinds):
        return False
    expected = {
        "apparent_linear": {"generic", "apparent"},
        "apparent_saturation": {"generic", "apparent"},
        "effective": {"generic", "effective"},
        "four_probe": {"generic", "four_probe"},
        "contact_corrected": {"generic", "contact_corrected"},
    }[category]
    return all(kind in expected for kind in kinds)


def _standard_uncertainty(container: Mapping[str, Any]) -> Tuple[Optional[float], str]:
    """Return (one-sigma uncertainty, COMPLETE/INCOMPLETE/INVALID)."""
    raw = None
    found = False
    for key in ("standard_uncertainty_cm2_Vs", "uncertainty_cm2_Vs", "standard_uncertainty"):
        if container.get(key) is not None:
            raw = container[key]
            found = True
            break
    if not found:
        block = container.get("uncertainty")
        if block is not None:
            if not isinstance(block, Mapping):
                return None, "INVALID"
            for key in ("standard_uncertainty", "standard", "std", "sigma"):
                if block.get(key) is not None:
                    raw = block[key]
                    found = True
                    break
            if not found and block.get("value") is not None and _normalise(
                    block.get("kind", block.get("type", ""))) in ("standard", "standard_uncertainty", "1sigma", "1_sigma"):
                raw = block["value"]
                found = True
            unit = block.get("unit")
            if unit is not None and _unit(unit) != "cm2_Vs":
                return None, "INVALID"
    if not found:
        return None, "INCOMPLETE"
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or raw < 0:
        return None, "INVALID"
    return float(raw), "COMPLETE"


def _conditions(container: Mapping[str, Any]) -> dict:
    result = {}
    sources = [container]
    for key in ("conditions", "measurement", "valid_window"):
        block = container.get(key)
        if isinstance(block, Mapping):
            sources.append(block)
    for canonical, aliases in _CONDITION_ALIASES.items():
        for source in sources:
            for alias in aliases:
                if source.get(alias) is not None:
                    result[canonical] = source[alias]
                    break
            if canonical in result:
                break
    return result


def _same_condition(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        if not math.isfinite(left) or not math.isfinite(right):
            return False
        return math.isclose(float(left), float(right), rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(_same_condition(a, b) for a, b in zip(left, right))
    return _normalise(left) == _normalise(right)


def _compare_conditions(report: Mapping[str, Any], reported: Mapping[str, Any],
                        estimate: Mapping[str, Any], explicit: bool,
                        policy: ComparisonPolicy) -> Tuple[Optional[bool], list, list]:
    # Report-level measurement/condition metadata describes the extraction.
    # It is deliberately not copied to the author-reported side: doing so would
    # manufacture evidence that the reported value used those conditions.
    extracted_source = dict(report)
    extracted_source["conditions"] = report.get("conditions")
    extracted_source["measurement"] = report.get("measurement")
    extracted_source["valid_window"] = estimate.get("valid_window")
    if isinstance(estimate.get("conditions"), Mapping):
        extracted_source["conditions"] = estimate["conditions"]
    left = _conditions(reported)
    right = _conditions(extracted_source)
    reasons, codes = [], []
    keys = sorted(set(left) | set(right))
    conflicts = [key for key in keys if key in left and key in right and not _same_condition(left[key], right[key])]
    if conflicts:
        for key in conflicts:
            reasons.append("Condition mismatch for " + key + ": reported=" + str(left[key]) +
                           ", extracted=" + str(right[key]) + ".")
            codes.append("CONDITION_MISMATCH_" + key.upper())
        return False, reasons, codes
    missing = [key for key in policy.required_conditions if key not in left or key not in right]
    if missing and not explicit:
        reasons.append("Required condition evidence is missing on one side: " + ", ".join(missing) + ".")
        codes.append("MISSING_CONDITION_EVIDENCE")
        return None, reasons, codes
    if explicit and missing:
        reasons.append("The explicit comparable_estimate_id supplies the condition-comparability assertion; "
                       "unlisted conditions were not independently checked: " + ", ".join(missing) + ".")
        codes.append("EXPLICIT_CONDITION_COMPARABILITY")
    else:
        matched = [key for key in policy.required_conditions if key in left and key in right]
        reasons.append("Declared conditions match: " + (", ".join(matched) if matched else "no required conditions configured") + ".")
        codes.append("CONDITIONS_MATCH")
    return True, reasons, codes


def compare_reported_mobility(report: Mapping[str, Any],
                              reported: Optional[Mapping[str, Any]] = None,
                              *, policy: Any = None) -> dict:
    """Compare a reported mobility without inventing comparability.

    Parameters
    ----------
    report
        Existing report containing ``reported`` and ``estimates``.  An
        optional report-level ``measurement`` or ``conditions`` mapping can
        supply extraction conditions; estimate ``valid_window`` is also used.
    reported
        Optional override for ``report['reported']``.  The input is not edited.
    policy
        :class:`ComparisonPolicy` or a mapping of its fields.

    Returns
    -------
    dict
        A strict-JSON-compatible result.  ``status`` is PASS, FAIL,
        NOT_EVALUABLE or NOT_APPLICABLE.  NOT_EVALUABLE always has null ratio
        and difference fields and ``review_required=True``.  ``ratio`` is a
        compatibility alias for ``reported_to_extracted_ratio``.
        ``relative_difference`` is signed: ``(reported-extracted)/extracted``.
    """
    if not isinstance(report, Mapping):
        raise TypeError("report must be a mapping")
    config = _policy(policy)
    if reported is None:
        reported = report.get("reported")
    if reported is None:
        return _base_result("NOT_APPLICABLE", comparable=None,
                            comparability_reasons=["No author-reported mobility was supplied."],
                            reason_codes=["NO_REPORTED_VALUE"])
    if not isinstance(reported, Mapping):
        return _not_evaluable("INVALID_REPORTED_BLOCK", "reported must be an object when supplied.")
    value, error = _reported_value(reported)
    if error is not None:
        return error
    if value is None:
        return _base_result("NOT_APPLICABLE", comparable=None,
                            comparability_reasons=["No author-reported mobility was supplied."],
                            reason_codes=["NO_REPORTED_VALUE"])

    common = {"reported_value": value, "reported_method": reported.get("method")}
    method = reported.get("method")
    if not isinstance(method, str) or not method.strip():
        return _not_evaluable(
            "MISSING_REPORTED_METHOD",
            "A reported value without an explicit method is not evaluable; no ratio was calculated.",
            **common,
        )
    category = _method_category(method)
    if category is None:
        return _not_evaluable(
            "AMBIGUOUS_REPORTED_METHOD",
            "The reported method is missing a unique conservative mapping to an extracted mobility definition.",
            **common,
        )
    common["comparison_category"] = category
    if not _definition_matches(category, reported.get("quantity"), reported.get("definition")):
        return _not_evaluable(
            "PHYSICAL_DEFINITION_MISMATCH",
            "The reported quantity/definition does not match " + _CATEGORY_LABELS[category] + ".",
            **common,
        )
    if _unit(reported.get("unit"), "cm2_Vs") != "cm2_Vs":
        return _not_evaluable(
            "REPORTED_UNIT_MISMATCH",
            "The reported mobility unit is not the canonical cm2_Vs unit.",
            **common,
        )

    estimates = report.get("estimates", [])
    if not isinstance(estimates, (list, tuple)):
        return _not_evaluable("INVALID_ESTIMATES", "report.estimates must be an array.", **common)
    explicit_id = reported.get("comparable_estimate_id")
    explicit = explicit_id is not None and str(explicit_id).strip() != ""
    if explicit:
        selected = [item for item in estimates if isinstance(item, Mapping) and
                    item.get("estimate_id") == explicit_id]
        if len(selected) != 1:
            return _not_evaluable(
                "INVALID_COMPARABLE_ESTIMATE_ID",
                "comparable_estimate_id must identify exactly one extracted estimate.",
                **common,
            )
    else:
        selected = [item for item in estimates if isinstance(item, Mapping) and
                    _method_category(item.get("method")) == category]
        if not selected:
            return _not_evaluable(
                "NO_COMPARABLE_ESTIMATE",
                "No independently extracted estimate matches " + _CATEGORY_LABELS[category] + ".",
                **common,
            )
        if len(selected) > 1:
            return _not_evaluable(
                "AMBIGUOUS_COMPARABLE_ESTIMATE",
                "More than one estimate matches the declaration; supply reported.comparable_estimate_id.",
                **common,
            )
    estimate = selected[0]
    common.update(estimate_id=estimate.get("estimate_id"),
                  extracted_method=estimate.get("method"))
    if _method_category(estimate.get("method")) != category:
        return _not_evaluable(
            "EXTRACTED_METHOD_MISMATCH",
            "The explicitly selected estimate does not have the reported physical method/definition.",
            **common,
        )
    if not _definition_matches(category, estimate.get("quantity"), estimate.get("definition")):
        return _not_evaluable(
            "EXTRACTED_DEFINITION_MISMATCH",
            "The selected estimate quantity is not " + _CATEGORY_LABELS[category] + ".",
            **common,
        )
    if _unit(estimate.get("unit")) != "cm2_Vs":
        return _not_evaluable(
            "EXTRACTED_UNIT_MISMATCH",
            "The selected estimate does not use the canonical cm2_Vs unit.",
            **common,
        )
    extracted = estimate.get("value")
    if isinstance(extracted, bool) or not isinstance(extracted, (int, float)) or not math.isfinite(extracted) or extracted <= 0:
        return _not_evaluable(
            "INVALID_EXTRACTED_VALUE",
            "A ratio requires a finite, strictly positive extracted mobility.",
            **common,
        )
    extracted = float(extracted)

    conditions_ok, reasons, codes = _compare_conditions(
        report, reported, estimate, explicit, config)
    if conditions_ok is not True:
        return _not_evaluable(
            codes[0] if codes else "CONDITIONS_NOT_COMPARABLE",
            " ".join(reasons) or "Measurement conditions are not comparable.",
            conditions_comparable=conditions_ok,
            **common,
        )
    reasons.insert(0, "Physical definition and method match: " + _CATEGORY_LABELS[category] + ".")
    codes.insert(0, "METHOD_AND_DEFINITION_MATCH")

    ratio = value / extracted
    absolute = value - extracted
    relative = absolute / extracted
    if not all(math.isfinite(item) for item in (ratio, absolute, relative)):
        return _not_evaluable(
            "NUMERIC_COMPARISON_OVERFLOW",
            "The numeric comparison exceeded finite floating-point range; no ratio was retained.",
            conditions_comparable=True,
            **common,
        )
    reported_u, reported_u_status = _standard_uncertainty(reported)
    extracted_u, extracted_u_status = _standard_uncertainty(estimate)
    uncertainty_status = ("INVALID" if "INVALID" in (reported_u_status, extracted_u_status)
                          else "COMPLETE" if reported_u_status == extracted_u_status == "COMPLETE"
                          else "INCOMPLETE")
    combined = None
    z_score = None
    if uncertainty_status == "COMPLETE":
        combined = math.hypot(reported_u, extracted_u)
        if not math.isfinite(combined):
            combined = None
            uncertainty_status = "INVALID"
        elif combined > 0:
            z_score = abs(absolute) / combined
            if not math.isfinite(z_score):
                z_score = None

    within_tolerance = abs(absolute) <= max(
        config.absolute_tolerance, config.relative_tolerance * extracted)
    within_uncertainty = (
        combined is not None and abs(absolute) <= config.z_threshold * combined)
    consistent = within_tolerance or within_uncertainty
    basis = []
    if within_tolerance:
        basis.append("configured_tolerance")
    if within_uncertainty:
        basis.append("combined_standard_uncertainty")
    if uncertainty_status == "INCOMPLETE":
        reasons.append("One or both one-standard uncertainties are missing; missing precision is not treated as zero.")
        codes.append("UNCERTAINTY_INCOMPLETE")
    elif uncertainty_status == "INVALID":
        reasons.append("Uncertainty metadata is invalid or has an incompatible unit.")
        codes.append("UNCERTAINTY_INVALID")
    else:
        reasons.append("Consistency includes the quadrature-combined reported and extracted one-standard uncertainties.")
        codes.append("UNCERTAINTY_COMBINED")

    return _base_result(
        "PASS" if consistent else "FAIL",
        **common,
        extracted_value=extracted,
        reported_to_extracted_ratio=ratio,
        ratio=ratio,
        absolute_difference=absolute,
        relative_difference=relative,
        comparable=True,
        conditions_comparable=True,
        comparability_reasons=reasons,
        reason_codes=codes,
        reported_standard_uncertainty=reported_u,
        extracted_standard_uncertainty=extracted_u,
        combined_standard_uncertainty=combined,
        normalized_difference=z_score,
        uncertainty_status=uncertainty_status,
        uncertainty_aware=uncertainty_status == "COMPLETE",
        consistency_basis=basis,
        discrepancy_flag=not consistent,
        review_required=uncertainty_status != "COMPLETE",
        policy=asdict(config),
    )


# A concise alias for callers that already use the module name as context.
compare_reported = compare_reported_mobility


__all__ = [
    "ComparisonPolicy", "DEFAULT_COMPARISON_POLICY",
    "compare_reported_mobility", "compare_reported",
]
