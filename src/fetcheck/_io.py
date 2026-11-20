"""Strict JSON input and isolated file assessment, shared by OECheck plugins."""
from pathlib import Path
import json

from ._report import report_for, invalid

def failure(record_id, detail, package, version):
    return invalid(report_for({"record_id": record_id}, package, version, "input adapter"), detail)

def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result

def load_json(path):
    def bad_constant(value):
        raise ValueError("non-finite JSON constant: " + value)
    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      parse_constant=bad_constant, object_pairs_hook=_pairs)

def assess_files(src, output, assessor, package, version):
    src = Path(src)
    paths = sorted(src.glob("*.json")) if src.is_dir() else [src]
    if not paths:
        return 2
    output = Path(output) if output else (src / "reports" if src.is_dir() else src.parent / "reports")
    if src.is_dir() and output.suffix.lower() == ".json":
        raise ValueError("directory input requires an output directory")
    failed = False
    for path in paths:
        try:
            report = assessor(load_json(path))
        except (OSError, ValueError, TypeError) as exc:
            report = failure(path.stem, str(exc), package, version)
        target = output if not src.is_dir() and output.suffix.lower() == ".json" else output / (path.stem + ".report.json")
        # Source-based names prevent record_id path traversal and report collisions.
        if target.resolve() == path.resolve():
            raise ValueError("output must not overwrite an input record")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
        print(str(path.name) + ": " + report["verdict"] + " -> " + str(target))
        failed |= report["verdict"] in ("INVALID DATA", "ERROR")
    return 1 if failed else 0

