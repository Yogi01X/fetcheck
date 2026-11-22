import importlib.util
from pathlib import Path


def _dashboard():
    path = Path(__file__).resolve().parents[1] / "examples" / "make_trial_dashboard.py"
    spec = importlib.util.spec_from_file_location("fetcheck_trial_dashboard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_trial_dashboard_pairs_records_by_record_id():
    rows = _dashboard().collect()
    assert rows
    assert all(record.get("record_id") == report.get("record_id")
               for _, report, record in rows)
    assert all(record.get("source")
               for rel, _, record in rows if rel.startswith("reports/"))
