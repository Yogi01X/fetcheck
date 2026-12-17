"""Replay the deterministic synthetic boundary implementation evaluation."""
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load_module():
    path = ROOT / "evaluation" / "run_boundary_evaluation.py"
    spec = importlib.util.spec_from_file_location("fetcheck_boundary_evaluation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_boundary_evaluation_replays_committed_scores():
    module = _load_module()
    cases = module.build_cases()
    assert len(cases) == 36
    assert len({item["case_id"] for item in cases}) == 36
    assert {item["bucket"] for item in cases} == set(module.BUCKETS)

    results = module.evaluate()
    summary = results["summary"]
    assert summary["total"] == summary["passed"] == 36, [
        (row["case_id"], row["mismatches"]) for row in results["cases"] if not row["passed"]
    ]
    assert summary["failed"] == 0
    assert summary["false_acceptance"] == 0
    assert summary["false_refusal"] == 0
    assert summary["numeric_regressions"] == 0

    committed = json.loads((ROOT / "evaluation" / "boundary_scores.json").read_text(
        encoding="utf-8"))
    assert module.canonical(results) == module.canonical(committed)
    assert module.canonical(module.evaluate()) == module.canonical(results)


def test_reliability_roundoff_does_not_change_admission():
    import math
    from fetcheck.diagnostics import R_RELIABLE, r1_reliability_factor

    for value in (math.nextafter(R_RELIABLE, 0.0), R_RELIABLE,
                  math.nextafter(R_RELIABLE, 1.0)):
        check = r1_reliability_factor(value)
        assert check["value"] == value
        assert check["flag"] == "WARN"
    assert r1_reliability_factor(R_RELIABLE + 1e-10)["flag"] == "OK"
    assert r1_reliability_factor(R_RELIABLE - 1e-10)["flag"] == "WARN"
