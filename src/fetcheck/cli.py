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
from ._io import assess_files, failure
from ._report import number
from . import __version__

_FLOAT_FIELDS = ("L_cm", "W_cm", "Ci_F_cm2", "vds_V", "vth_V",
                 "reported_mu", "temperature_K", "scan_rate_V_s")
_VG_ALIASES = ("vg_V", "vg", "VG")
_IDS_ALIASES = ("ids_A", "ids", "ids_2p_A")


def _assess_file(path: Path, out_dir: Path) -> dict:
    from ._io import load_json
    report = assess_record(load_json(path))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{path.stem}.report.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False, allow_nan=False)
    print(f"{path.name}: verdict={report['verdict']} "
          f"(fail={report['n_fail']}, warn={report['n_warn']}) "
          f"-> {out_path}")
    return report


def _f(row, key):
    v = row.get(key)
    if v in (None, ""):
        return None
    return number(v, key)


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
        "measurement": {"technique": "fet_2p", "regime": row.get("regime") or None,
                        "vds_V": _f(row, "vds_V"),
                        "temperature_K": _f(row, "temperature_K"),
                        "scan_rate_V_s": _f(row, "scan_rate_V_s"),
                        "hysteresis_direction":
                            row.get("hysteresis_direction") or None},
        "reported": {"mobility_cm2_Vs": _f(row, "reported_mu")},
        "options": {"vth_V": _f(row, "vth_V"),
                    "gca_valid": {"true": True, "false": False}.get((row.get("gca_valid") or "").lower()),
                    "carrier_type": row.get("carrier_type") or None},
        "curves": {},
    }
    if row.get("fit_min_V") and row.get("fit_max_V"):
        record["options"]["fit_range_lin"] = [_f(row, "fit_min_V"), _f(row, "fit_max_V")]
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
    if out_path.resolve() == input_path.resolve():
        raise ValueError("output must not overwrite input CSV")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    failed = False
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_cols)
        writer.writeheader()
        for row in rows:
            known = _FLOAT_FIELDS + ("label", "regime", "hysteresis_direction", "curve_file",
                                     "fit_min_V", "fit_max_V", "gca_valid", "carrier_type")
            aliases = {key.lower(): key for key in known}
            row = {aliases.get(key.strip().lower(), key): value for key, value in row.items() if key}
            try:
                report = assess_record(_record_from_row(row, input_path.parent))
            except (OSError, ValueError, TypeError) as exc:
                report = failure(row.get("label", "UNKNOWN"), str(exc), "fetcheck", __version__)
            ext = report["extracted"]
            failed |= report["verdict"] == "INVALID DATA"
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
                "reported_mu": (report.get("reported") or {}).get("mobility_cm2_Vs"),
                "flags": "; ".join(f"{c['id']}:{c['flag']}"
                                   for c in report["checks"]),
            })
            print(f"{report['record_id']}: {report['verdict']}")
    print(f"batch report written to {out_path}")
    return 1 if failed else 0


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
        return assess_files(args.input, args.output, assess_record, "fetcheck", __version__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
