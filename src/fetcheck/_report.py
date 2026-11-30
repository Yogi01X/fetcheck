"""OECheck 0.2 report contract. Stdlib only; mirrored across standalone plugins."""
from __future__ import annotations

import hashlib
import json
import math

SCHEMA_VERSION = "0.2.0"
RULE_VERSION = "0.2.1"

def clean(value):
    """Return strict JSON-compatible values without leaking non-finite numbers."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if hasattr(value, "tolist"):
        return clean(value.tolist())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return str(value)

def report_for(record, name, version, framework):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=True, default=str)
    record = record if isinstance(record, dict) else {}
    result = {
        "schema_version": SCHEMA_VERSION,
        "record_id": str(record.get("record_id") or "UNKNOWN"),
        "source": clean(record.get("source")),
        "reported": clean(record.get("reported")),
        "package": {"name": name, "version": version, "framework": framework},
        "provenance": {"input_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                       "ruleset_version": version},
        "input_validity": "VALID", "applicability": "UNKNOWN",
        "completeness": "NONE", "extracted": {}, "checks": [],
        "estimates": [], "recommended_estimate_id": None, "corrected": None,
        "errors": [],
    }
    if not record.get("record_id"):
        add_check(result, "oecheck.record_id", "NOTE", "Supply a stable record_id for traceability.", target="input")
    if not record.get("source"):
        add_check(result, "oecheck.source", "NOTE", "Supply a source reference and location for traceability.", target="input")
    return result

def add_check(report, check_id, flag, detail, value=None, *,
              target="extraction_method", required=True, evidence=None):
    report["checks"].append({
        "id": check_id, "rule_version": RULE_VERSION, "flag": flag,
        "target": target, "required": required, "value": clean(value),
        "detail": detail, "evidence": evidence,
    })

def estimate(report, estimate_id, quantity, value, unit, method, *,
             eligible=True, assumptions=(), valid_window=None, uncertainty=None,
             caveat="", as_reported=None):
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("estimate value must be finite")
    item = {
        "estimate_id": estimate_id, "quantity": quantity, "value": float(value),
        "unit": unit, "method": method, "eligible": bool(eligible),
        "assumptions": list(assumptions), "valid_window": valid_window,
        "uncertainty": uncertainty, "caveat": caveat, "as_reported": as_reported,
    }
    report["estimates"].append(item)
    return item

def finish(report):
    checks = report["checks"]
    report["n_fail"] = sum(c["flag"] == "FAIL" for c in checks)
    report["n_warn"] = sum(c["flag"] == "WARN" for c in checks)
    if report["input_validity"] == "INVALID":
        verdict = "INVALID DATA"
    elif report["applicability"] == "NOT_APPLICABLE":
        verdict = "NOT APPLICABLE"
    elif report["input_validity"] == "MISSING" or report["applicability"] != "APPLICABLE":
        verdict = "INSUFFICIENT DATA"
    elif report["n_fail"]:
        verdict = "UNRELIABLE"
    elif not report["estimates"]:
        verdict = "INSUFFICIENT DATA"
    elif report["n_warn"] or any(c["required"] and c["flag"] == "NOTE" for c in checks):
        verdict = "CAUTION"
    else:
        verdict = "PASS"
    report["verdict"] = verdict
    # A numerical candidate can be retained for audit when the model is not
    # applicable, but it must not be exposed as database-eligible.  This
    # keeps candidate extraction separate from recommendation eligibility.
    if report["input_validity"] != "VALID" or report["applicability"] != "APPLICABLE":
        for item in report["estimates"]:
            item["eligible"] = False
    if report["input_validity"] == "VALID" and report["applicability"] == "APPLICABLE":
        candidates = [e for e in report["estimates"] if e["eligible"]]
        if candidates:
            selected = candidates[-1]  # plugins append preferred methods last
            report["recommended_estimate_id"] = selected["estimate_id"]
            report["corrected"] = dict(selected)
    result = clean(report)
    json.dumps(result, allow_nan=False)
    validate_report(result)
    return result

def invalid(report, detail):
    report["input_validity"] = "INVALID"
    report["errors"].append({"code": "invalid_input", "detail": detail})
    add_check(report, report["package"]["name"] + ".input", "FAIL", detail,
              target="input")
    return finish(report)

def number(value, name, *, positive=False, nonnegative=False):
    if isinstance(value, bool):
        raise ValueError(name + " must be numeric, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(name + " must be a finite number") from None
    if not math.isfinite(result):
        raise ValueError(name + " must be finite")
    if positive and result <= 0:
        raise ValueError(name + " must be positive")
    if nonnegative and result < 0:
        raise ValueError(name + " must be nonnegative")
    return result

def validate_report(report):
    """Validate the portable envelope; JSON Schema adds field-level validation."""
    json.dumps(report, allow_nan=False)
    required = ("schema_version", "record_id", "package", "provenance",
                "input_validity", "applicability", "checks", "estimates",
                "verdict", "corrected")
    missing = [k for k in required if k not in report]
    if missing:
        raise ValueError("report missing " + ", ".join(missing))
    if report["schema_version"] != SCHEMA_VERSION:
        raise ValueError("unsupported report schema version")
    ids = [c["id"] for c in report["checks"]]
    if len(ids) != len(set(ids)):
        raise ValueError("check IDs must be unique within a report")
    if any(c["flag"] not in ("OK", "NOTE", "WARN", "FAIL") for c in report["checks"]):
        raise ValueError("invalid check flag")
    estimates = {e["estimate_id"]: e for e in report["estimates"]}
    chosen = report.get("recommended_estimate_id")
    if chosen is not None and (chosen not in estimates or not estimates[chosen]["eligible"]):
        raise ValueError("recommendation must reference an eligible estimate")
    if report["corrected"] is not None and chosen is None:
        raise ValueError("corrected value requires a recommendation")
    for key, allowed in (("input_validity", ("VALID", "MISSING", "INVALID")),
                         ("applicability", ("APPLICABLE", "UNKNOWN", "NOT_APPLICABLE")),
                         ("verdict", ("PASS", "CAUTION", "UNRELIABLE", "INSUFFICIENT DATA", "NOT APPLICABLE", "INVALID DATA", "ERROR"))):
        if report.get(key) not in allowed:
            raise ValueError("invalid " + key)
    if chosen is not None:
        if report["input_validity"] != "VALID" or report["applicability"] != "APPLICABLE":
            raise ValueError("recommendation requires valid input and applicable model")
        if report["corrected"] != estimates[chosen]:
            raise ValueError("corrected must match the recommended estimate")
    if (report["input_validity"] != "VALID" or report["applicability"] != "APPLICABLE") and any(
            e.get("eligible") for e in report["estimates"]):
        raise ValueError("eligible estimates require valid applicable input")
    if report["verdict"] == "PASS" and (not report["estimates"] or
            report["applicability"] != "APPLICABLE" or report["input_validity"] != "VALID" or
            any(c["flag"] in ("FAIL", "WARN") or c.get("required", True) and c["flag"] == "NOTE" for c in report["checks"])):
        raise ValueError("PASS requires completed applicable checks")
    return report
