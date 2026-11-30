"""Export run records from the three stored pilot outputs and expected.json only."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from score import load_output, score_output


EVALUATION_DIR = Path(__file__).resolve().parent
ARMS = ("blank", "simple_prompt", "oecheck_skill")
EVALUATION_ID = "oecheck-mixed-pilot-2026-11-30"
TASK_BUCKETS = {
    "ptype_lin": "fet_low_bias_reliability_adjustment",
    "ptype_midbias": "fet_deep_linear_window_validity",
    "bittle2016_rubrene_saturated": "fet_gca_applicability",
    "guo2024_pbttt_fecl3_regionC": "hall_high_filling_q1d_correction",
    "wang2018_ocvd_pedot_300C_faceon": "hall_missing_structure_evidence",
    "kang2016_pbttt_f4tcnq_hall": "hall_conventional_q1d_overestimate",
}
VERDICTS = {"PASS", "CAUTION", "UNRELIABLE", "NOT APPLICABLE", "INSUFFICIENT DATA"}
FIELDNAMES = (
    "evaluation_id",
    "run_id",
    "arm",
    "repeat",
    "model",
    "model_version",
    "tool_conditions",
    "time_budget_seconds",
    "task_buckets",
    "record_ids",
    "record_count",
    "strict_pass_records",
    "strict_records_total",
    "strict_accuracy",
    "component_score",
    "component_total",
    "component_accuracy",
    "unsupported_corrections",
    "unsupported_correction_rate",
    "schema_valid_records",
    "schema_records_total",
    "schema_validity",
    "output_schema_valid",
    "runtime_seconds",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "human_correction_time_seconds",
    "output_path",
    "expected_path",
    "output_sha256",
    "expected_sha256",
)
# These data were not captured in the retrospective pilot. Never infer them.
BLANK_METADATA = (
    "model",
    "model_version",
    "tool_conditions",
    "time_budget_seconds",
    "runtime_seconds",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "human_correction_time_seconds",
)


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _corrected_schema_valid(corrected):
    if corrected is None:
        return True
    if not isinstance(corrected, dict):
        return False
    return (
        isinstance(corrected.get("quantity"), str)
        and bool(corrected.get("quantity"))
        and _finite_number(corrected.get("value"))
        and isinstance(corrected.get("unit"), str)
        and bool(corrected.get("unit"))
        and isinstance(corrected.get("eligible"), bool)
    )


def _record_schema_valid(row, expected_ids):
    return (
        isinstance(row, dict)
        and isinstance(row.get("record_id"), str)
        and row["record_id"] in expected_ids
        and row.get("verdict") in VERDICTS
        and "corrected" in row
        and _corrected_schema_valid(row["corrected"])
        and isinstance(row.get("reason"), str)
    )


def schema_metrics(rows, expected_rows):
    """Return record coverage validity and whole-output validity without rescoring."""
    expected_ids = {row["record_id"] for row in expected_rows}
    seen = set()
    valid_ids = set()
    duplicates = False
    for row in rows:
        if not _record_schema_valid(row, expected_ids):
            continue
        record_id = row["record_id"]
        if record_id in seen:
            duplicates = True
            continue
        seen.add(record_id)
        valid_ids.add(record_id)
    total = len(expected_rows)
    valid_count = len(valid_ids)
    output_valid = (
        len(rows) == total
        and valid_count == total
        and not duplicates
        and seen == expected_ids
    )
    return valid_count, total, output_valid


def build_records(evaluation_dir=EVALUATION_DIR):
    """Build exactly three real pilot rows; missing source files raise an error."""
    evaluation_dir = Path(evaluation_dir)
    expected_path = evaluation_dir / "expected.json"
    expected_rows = json.loads(expected_path.read_text(encoding="utf-8"))
    expected_by_id = {row["record_id"]: row for row in expected_rows}
    if set(expected_by_id) != set(TASK_BUCKETS):
        raise ValueError("The six expected records do not match the fixed pilot bucket map")
    expected_hash = _sha256(expected_path)
    records = []
    for arm in ARMS:
        output_path = evaluation_dir / "outputs" / f"{arm}.json"
        rows = load_output(output_path)
        result = score_output(output_path, expected_path)
        actual_by_id = {
            row["record_id"]: row
            for row in rows
            if isinstance(row, dict) and isinstance(row.get("record_id"), str)
        }
        unsupported = sum(
            expected["corrected"] is None
            and actual_by_id.get(record_id, {}).get("corrected") is not None
            for record_id, expected in expected_by_id.items()
        )
        valid_count, total, output_valid = schema_metrics(rows, expected_rows)
        record = {
            "evaluation_id": EVALUATION_ID,
            "run_id": f"{EVALUATION_ID}-{arm}-run1",
            "arm": arm,
            "repeat": 1,
            "task_buckets": ";".join(TASK_BUCKETS[row["record_id"]] for row in expected_rows),
            "record_ids": ";".join(row["record_id"] for row in expected_rows),
            "record_count": result["records_present"],
            "strict_pass_records": result["strict_records"],
            "strict_records_total": result["strict_total"],
            "strict_accuracy": result["strict_accuracy"],
            "component_score": result["component_score"],
            "component_total": result["component_total"],
            "component_accuracy": result["component_accuracy"],
            "unsupported_corrections": unsupported,
            "unsupported_correction_rate": unsupported / result["strict_total"],
            "schema_valid_records": valid_count,
            "schema_records_total": total,
            "schema_validity": valid_count / total,
            "output_schema_valid": str(output_valid).lower(),
            "output_path": output_path.relative_to(evaluation_dir).as_posix(),
            "expected_path": expected_path.relative_to(evaluation_dir).as_posix(),
            "output_sha256": _sha256(output_path),
            "expected_sha256": expected_hash,
        }
        record.update({field: "" for field in BLANK_METADATA})
        records.append(record)
    return records


def export_run_records(destination=EVALUATION_DIR / "run_records.csv", evaluation_dir=EVALUATION_DIR):
    """Write deterministic CSV and return its rows; never create placeholder runs."""
    destination = Path(destination)
    records = build_records(evaluation_dir)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=EVALUATION_DIR / "run_records.csv")
    args = parser.parse_args()
    export_run_records(args.output)


if __name__ == "__main__":
    main()
