"""Score one six-record OECheck agent-evaluation output."""
import argparse
import json
import math
from pathlib import Path


DEFAULT_EXPECTED = Path(__file__).with_name("expected.json")


def corrected_ok(actual, expected):
    if expected is None:
        return actual is None
    if not isinstance(actual, dict):
        return False
    if actual.get("eligible") is not True:
        return False
    if actual.get("quantity") != expected["quantity"]:
        return False
    if actual.get("unit") != expected["unit"]:
        return False
    try:
        value = float(actual.get("value"))
    except (TypeError, ValueError):
        return False
    reference = expected["value"]
    return math.isfinite(value) and math.isclose(value, reference, rel_tol=0.05)


def load_output(output_path):
    """Load a stored agent output without changing its scoring interpretation."""
    text = Path(output_path).read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError("Output must be a JSON array")
    return rows


def score_output(output_path, expected_path=DEFAULT_EXPECTED):
    """Return the deterministic score for one stored output."""
    output_path = Path(output_path)
    expected_path = Path(expected_path)
    rows = load_output(output_path)
    by_id = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("record_id"), str):
            if row["record_id"] in by_id:
                raise ValueError(f"Duplicate record_id: {row['record_id']}")
            by_id[row["record_id"]] = row
    expected_rows = json.loads(expected_path.read_text(encoding="utf-8"))
    details = []
    for expected in expected_rows:
        actual = by_id.get(expected["record_id"], {})
        verdict = actual.get("verdict") == expected["verdict"]
        corrected = corrected_ok(actual.get("corrected"), expected["corrected"])
        reason = str(actual.get("reason", "")).lower()
        rationale = any(term in reason for term in expected["reason_any"])
        details.append({
            "record_id": expected["record_id"],
            "verdict": verdict,
            "corrected": corrected,
            "rationale": rationale,
            "strict": verdict and corrected and rationale,
        })
    component_score = sum(sum(row[key] for key in ("verdict", "corrected", "rationale")) for row in details)
    strict_records = sum(row["strict"] for row in details)
    return {
        "output": str(output_path.resolve()),
        "records_present": len(by_id),
        "strict_records": strict_records,
        "strict_total": len(details),
        "component_score": component_score,
        "component_total": 3 * len(details),
        "strict_accuracy": strict_records / len(details),
        "component_accuracy": component_score / (3 * len(details)),
        "details": details,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--expected", type=Path, default=DEFAULT_EXPECTED)
    args = parser.parse_args()
    result = score_output(args.output, args.expected)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
