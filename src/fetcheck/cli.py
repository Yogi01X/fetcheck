"""Command-line interface for fetcheck (mirrors the q1d_hall CLI pattern).

Subcommands
-----------
    fetcheck check                      built-in self-tests on the synthetic
                                        GCA device (like `q1d_hall.py check`)
    fetcheck assess record.json         one literature record -> JSON report
    fetcheck assess records/            batch directory of JSON records
    fetcheck batch input.csv            one CSV row per record -> CSV report
                                        (like `q1d_hall.py batch`)

Batch CSV columns (case-insensitive; only `label` is required):
    label, L_cm, W_cm, Ci_F_cm2, vds_V, vth_V, reported_mu, regime,
    temperature_K, scan_rate_V_s, hysteresis_direction, curve_file
`curve_file` (optional) points to a CSV with columns vg_V and ids_A
(aliases: vg / VG, ids / ids_2p_A), resolved relative to the batch file.
Rows without curves or geometry simply get NOTE-flagged checks.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from .record import assess_record
from .selfcheck import run_checks

_FLOAT_FIELDS = ("L_cm", "W_cm", "Ci_F_cm2", "vds_V", "vth_V",
                 "reported_mu", "temperature_K", "scan_rate_V_s")
_VG_ALIASES = ("vg_V", "vg", "VG")
_IDS_ALIASES = ("ids_A", "ids", "ids_2p_A")


def _assess_file(path: Path, out_dir: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        record = json.load(fh)
    report = assess_record(record)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{report['record_id']}.report.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
    print(f"{path.name}: verdict={report['verdict']} "
          f"(fail={report['n_fail']}, warn={report['n_warn']}) "
          f"-> {out_path}")
    return report


def _f(row, key):
    v = row.get(key)
    if v in (None, "", "nan"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _load_curve(path: Path):
    """Load a curve CSV with tolerant column aliases."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return None
    cols = rows[0].keys()
    vg_col = next((c for c in _VG_ALIASES if c in cols), None)
    ids_col = next((c for c in _IDS_ALIASES if c in cols), None)
    if vg_col is None or ids_col is None:
        return None
    vg = [float(r[vg_col]) for r in rows]
    ids = [float(r[ids_col]) for r in rows]
    return {"vg_V": vg, "ids_A": ids}


def _record_from_row(row, base_dir: Path):
    record = {
        "record_id": row.get("label", "UNNAMED"),
        "device": {"L_cm": _f(row, "L_cm"), "W_cm": _f(row, "W_cm"),
                   "Ci_F_cm2": _f(row, "Ci_F_cm2")},
        "measurement": {"regime": row.get("regime") or None,
                        "vds_V": _f(row, "vds_V"),
                        "temperature_K": _f(row, "temperature_K"),
                        "scan_rate_V_s": _f(row, "scan_rate_V_s"),
                        "hysteresis_direction":
                            row.get("hysteresis_direction") or None},
        "reported": {"mobility_cm2_Vs": _f(row, "reported_mu")},
        "options": {"vth_V": _f(row, "vth_V")},
        "curves": {},
    }
    curve_ref = row.get("curve_file")
    if curve_ref:
        curve = _load_curve(base_dir / curve_ref)
        if curve is not None:
            curve["vds_V"] = record["measurement"]["vds_V"]
            record["curves"]["transfer_lin"] = curve
    return record


def _run_batch(input_path: Path, out_path: Path):
    with open(input_path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print(f"no records found in {input_path}", file=sys.stderr)
        return 2
    out_cols = ["label", "verdict", "n_fail", "n_warn",
                "mu_lin_fit", "r_lin", "mu_eff_lin", "mu_sat_fit",
                "mu_4pp_hofstein", "corrected_mu", "corrected_method",
                "reported_mu", "flags"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_cols)
        writer.writeheader()
        for row in rows:
            report = assess_record(_record_from_row(row, input_path.parent))
            ext = report["extracted"]
            db = report["corrected"] or {}
            writer.writerow({
                "label": report["record_id"],
                "verdict": report["verdict"],
                "n_fail": report["n_fail"],
                "n_warn": report["n_warn"],
                "mu_lin_fit": ext.get("mu_lin_fit"),
                "r_lin": ext.get("r_lin"),
                "mu_eff_lin": ext.get("mu_eff_lin"),
                "mu_sat_fit": ext.get("mu_sat_fit"),
                "mu_4pp_hofstein": ext.get("mu_4pp_hofstein_median"),
                "corrected_mu": db.get("value"),
                "corrected_method": db.get("method"),
                "reported_mu": db.get("as_reported"),
                "flags": "; ".join(f"{c['id']}:{c['flag']}"
                                   for c in report["checks"]),
            })
            print(f"{report['record_id']}: {report['verdict']}")
    print(f"batch report written to {out_path}")
    return 0


def _run_check():
    results = run_checks()
    for r in results:
        tag = "PASS" if r["passed"] else "FAIL"
        print(f"[{tag}] {r['name']}: {r['value']:.4g} (criterion {r['criterion']})")
    return 0 if results[-1]["passed"] else 1


def main(argv=None) -> int:
    # Windows consoles default to cp1252; force UTF-8 for CJK output
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="fetcheck",
                                     description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="run built-in synthetic self-checks")

    p = sub.add_parser("assess", help="assess literature FET record(s) (JSON)")
    p.add_argument("input", help="record JSON file or directory of records")
    p.add_argument("-o", "--output", help="output file or directory")

    p = sub.add_parser("batch", help="assess a CSV of records "
                                     "(one row per record)")
    p.add_argument("input", help="batch CSV file")
    p.add_argument("-o", "--output", help="output CSV "
                                          "(default: <input>_out.csv)")
    args = parser.parse_args(argv)

    if args.command == "check":
        return _run_check()
    if args.command == "batch":
        src = Path(args.input)
        out = Path(args.output) if args.output else \
            src.with_name(src.stem + "_out.csv")
        return _run_batch(src, out)
    if args.command == "assess":
        src = Path(args.input)
        if src.is_dir():
            out_dir = Path(args.output) if args.output else src / "reports"
            records = sorted(src.glob("*.json"))
            if not records:
                print(f"no JSON records found in {src}", file=sys.stderr)
                return 2
            for rec in records:
                _assess_file(rec, out_dir)
        else:
            out_dir = (Path(args.output)
                       if args.output and Path(args.output).suffix == ""
                       else Path(args.output).parent if args.output
                       else src.parent / "reports")
            _assess_file(src, out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
