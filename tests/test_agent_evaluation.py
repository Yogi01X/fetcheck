"""Regression tests for the retrospective agent-evaluation exporter."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DIR = ROOT / "docs" / "agent_evaluation"
sys.path.insert(0, str(EVALUATION_DIR))
import export_run_records as exporter  # noqa: E402
import score  # noqa: E402


EXPECTED_SCORES = {
    "blank": (1, 6, 6, 18),
    "simple_prompt": (2, 6, 11, 18),
    "oecheck_skill": (6, 6, 18, 18),
}


def _csv_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("arm", tuple(EXPECTED_SCORES))
def test_score_function_and_cli_compatibility(arm):
    output = EVALUATION_DIR / "outputs" / f"{arm}.json"
    result = score.score_output(output)
    observed = (
        result["strict_records"],
        result["strict_total"],
        result["component_score"],
        result["component_total"],
    )
    assert observed == EXPECTED_SCORES[arm]

    completed = subprocess.run(
        [sys.executable, str(EVALUATION_DIR / "score.py"), str(output)],
        check=True,
        capture_output=True,
        text=True,
    )
    cli_result = json.loads(completed.stdout)
    assert (
        cli_result["strict_records"],
        cli_result["strict_total"],
        cli_result["component_score"],
        cli_result["component_total"],
    ) == EXPECTED_SCORES[arm]


def test_exporter_provenance_and_only_real_pilot_rows(tmp_path):
    destination = tmp_path / "run_records.csv"
    exporter.export_run_records(destination)
    rows = _csv_rows(destination)
    assert [row["arm"] for row in rows] == list(exporter.ARMS)
    assert len(rows) == 3
    assert {row["repeat"] for row in rows} == {"1"}

    expected_path = EVALUATION_DIR / "expected.json"
    expected_hash = hashlib.sha256(expected_path.read_bytes()).hexdigest()
    for row in rows:
        source = EVALUATION_DIR / row["output_path"]
        assert source == EVALUATION_DIR / "outputs" / f"{row['arm']}.json"
        assert source.is_file()
        assert row["output_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
        assert row["expected_path"] == "expected.json"
        assert row["expected_sha256"] == expected_hash
        assert row["run_id"].endswith(f"-{row['arm']}-run1")


def test_unknown_execution_and_human_metadata_stays_blank(tmp_path):
    destination = tmp_path / "run_records.csv"
    exporter.export_run_records(destination)
    for row in _csv_rows(destination):
        for field in exporter.BLANK_METADATA:
            assert row[field] == ""
        # Derived scientific metrics are populated independently of metadata.
        assert row["schema_valid_records"] == "6"
        assert row["output_schema_valid"] == "true"
        assert row["unsupported_corrections"] == "0"


def test_deterministic_regeneration_matches_committed_csv(tmp_path):
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    exporter.export_run_records(first)
    exporter.export_run_records(second)
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() == (EVALUATION_DIR / "run_records.csv").read_bytes()


def test_template_has_header_but_no_fake_future_rows():
    template = EVALUATION_DIR / "run_records_template.csv"
    assert _csv_rows(template) == []
    with template.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        assert next(reader) == list(exporter.FIELDNAMES)
