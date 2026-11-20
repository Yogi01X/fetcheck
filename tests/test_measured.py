"""Offline test against attributed, checksum-pinned experimental raw data."""
import importlib.util
import json
from pathlib import Path


def test_published_condition_from_raw_archive(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "benchmarks/zhang2025/validate_measured.py"
    spec = importlib.util.spec_from_file_location("measured_benchmark", path)
    benchmark = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(benchmark)
    assert benchmark.ARCHIVE.exists(), "The pinned CC-BY source archive must ship with the benchmark"
    monkeypatch.setattr(benchmark, "HERE", tmp_path)
    benchmark.main()
    summary = json.loads((tmp_path / "results/summary.json").read_text())
    assert len(summary) == 16
    three = [r for r in summary if r["drain_V"] == -3]
    assert len(three) == 2
    assert all(3.2 <= r["mu_VG_minus40_cm2_Vs"] <= 3.6 for r in three)
    assert all(not r["recommended"] for r in summary if abs(r["drain_V"]) >= 12)
