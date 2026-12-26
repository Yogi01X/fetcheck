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
                 "reported_mu", "temperature_K", "scan_rate_V_s", "d4p_cm",
                 "current_detection_limit_A", "current_noise_A", "current_resolution_A",
                 "probe_voltage_resolution_V", "probe_voltage_noise_V",
                 "threshold_uncertainty_V", "probe_spacing_uncertainty_cm")
_VG_ALIASES = ("vg_V", "vg", "VG")
_IDS_ALIASES = ("ids_A", "ids", "ids_2p_A")
_VP1_ALIASES = ("vp1_V", "vp1", "VP1")
_VP2_ALIASES = ("vp2_V", "vp2", "VP2")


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
        reader = csv.reader(fh)
        header = next(reader, None)
        if not header:
            return None
        seen = set()
        for col in header:
            norm = col.strip().lower()
            if norm in seen:
                raise ValueError(f"duplicate CSV header column: {col!r}")
            seen.add(norm)
        rows = list(csv.DictReader(fh, fieldnames=header))
    if not rows:
        return None
    cols = header
    vg_col = next((c for c in _VG_ALIASES if c in cols), None)
    ids_col = next((c for c in _IDS_ALIASES if c in cols), None)
    if vg_col is None or ids_col is None:
        return None
    vg = [float(r[vg_col]) for r in rows]
    ids = [float(r[ids_col]) for r in rows]
    curve = {"vg_V": vg, "ids_A": ids}
    gate = [k for k in cols if k.strip().lower() in ("ig_a", "ig", "i_g_a", "gate_current_a")]
    if len(gate) > 1:
        raise ValueError("ambiguous gate-current columns")
    if gate:
        curve["ig_A"] = [float(r[gate[0]]) for r in rows]
    vp1_col = next((c for c in _VP1_ALIASES if c in cols), None)
    vp2_col = next((c for c in _VP2_ALIASES if c in cols), None)
    if (vp1_col is None) != (vp2_col is None):
        raise ValueError("curve CSV must contain both VP1 and VP2 for 4PP")
    if vp1_col is not None:
        curve["vp1_V"] = [float(r[vp1_col]) for r in rows]
        curve["vp2_V"] = [float(r[vp2_col]) for r in rows]
    if "probe_saturation" in cols:
        curve["probe_saturation"] = [str(r["probe_saturation"]).strip().lower() == "true" for r in rows]
    return curve


def _record_from_row(row, base_dir: Path):
    technique = (row.get("technique") or "fet_2p").strip().lower()
    regime = (row.get("regime") or "").strip().lower() or None
    record = {
        "record_id": row.get("label", "UNNAMED"),
        "source": {"type": row.get("source_type") or "unspecified",
                   "location": row.get("source_location") or "batch CSV"},
        "device": {"L_cm": _f(row, "L_cm"), "W_cm": _f(row, "W_cm"),
                   "Ci_F_cm2": _f(row, "Ci_F_cm2"), "d4p_cm": _f(row, "d4p_cm")},
        "measurement": {"technique": technique, "regime": regime,
                        "vds_V": _f(row, "vds_V"),
                        "temperature_K": _f(row, "temperature_K"),
                        "scan_rate_V_s": _f(row, "scan_rate_V_s"),
                        "hysteresis_direction":
                            row.get("hysteresis_direction") or None},
        "reported": {"mobility_cm2_Vs": _f(row, "reported_mu"),
                     "method": row.get("reported_method") or None},
        "options": {"vth_V": _f(row, "vth_V"),
                    "gca_valid": {"true": True, "false": False}.get((row.get("gca_valid") or "").strip().lower()),
                    "carrier_type": row.get("carrier_type") or None},
        "curves": {},
    }
    sat_valid = {"true": True, "false": False}.get((row.get("saturation_valid") or "").strip().lower())
    if sat_valid is not None:
        record["options"]["saturation_valid"] = sat_valid
    for key in ("current_sign_convention", "voltage_sign_convention", "current_measurement_status",
                "current_detection_limit_A", "current_noise_A", "current_resolution_A",
                "probe_voltage_resolution_V", "probe_voltage_noise_V",
                "threshold_uncertainty_V", "probe_spacing_uncertainty_cm"):
        value = _f(row, key) if key in _FLOAT_FIELDS else row.get(key)
        if value not in (None, ""):
            record["options"][key] = value
    if row.get("max_gate_to_drain_ratio"):
        record["options"]["max_gate_to_drain_ratio"] = _f(row, "max_gate_to_drain_ratio")
    if row.get("severe_gate_to_drain_ratio"):
        record["options"]["severe_gate_to_drain_ratio"] = _f(row, "severe_gate_to_drain_ratio")
    if row.get("model_evidence"):
        record["options"]["model_evidence"] = row["model_evidence"]
    if row.get("fit_min_V") and row.get("fit_max_V"):
        fit_range = [_f(row, "fit_min_V"), _f(row, "fit_max_V")]
        if technique == "fet_4pp":
            fit_key = "fit_range_4pp"
        elif regime == "saturation":
            fit_key = "fit_range_sat"
        else:
            fit_key = "fit_range_lin"
        record["options"][fit_key] = fit_range
    curve_ref = row.get("curve_file")
    if curve_ref:
        curve = _load_curve(base_dir / curve_ref)
        if curve is not None:
            curve["vds_V"] = record["measurement"]["vds_V"]
            if technique == "fet_4pp" and not {"vp1_V", "vp2_V"} <= set(curve):
                raise ValueError("fet_4pp batch rows require VP1 and VP2 curve columns")
            if technique == "fet_4pp":
                curve_key = "transfer_4pp"
            elif regime == "saturation":
                curve_key = "transfer_sat"
            else:
                curve_key = "transfer_lin"
            record["curves"][curve_key] = curve
    return record


def _run_batch(input_path: Path, out_path: Path):
    with open(input_path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader, None)
        if not header:
            rows = []
        else:
            seen = set()
            for col in header:
                norm = col.strip().lower()
                if norm in seen:
                    raise ValueError(f"duplicate CSV header column: {col!r}")
                seen.add(norm)
            rows = list(csv.DictReader(fh, fieldnames=header))
    if not rows:
        print(f"no records found in {input_path}", file=sys.stderr)
        return 2
    out_cols = ["label", "verdict", "n_fail", "n_warn",
                "mu_lin_fit", "r_lin", "mu_eff_lin", "mu_sat_fit",
                "mu_4pp_hofstein", "mu_4pp_diagnostic", "mu_4pp_recommended",
                "computationally_calculable", "scientifically_recommendable",
                "recommended_estimate_id", "corrected_mu", "corrected_method",
                "reported_mu", "input_validity", "measurement_reliability",
                "model_applicability", "extraction_validity",
                "reported_value_consistency", "uncertainty_assessment",
                "database_eligibility", "reported_extracted_ratio", "flags"]
    if out_path.resolve() == input_path.resolve():
        raise ValueError("output must not overwrite input CSV")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    failed = False
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=out_cols)
        writer.writeheader()
        for row in rows:
            known = _FLOAT_FIELDS + ("label", "regime", "hysteresis_direction", "curve_file",
                                     "fit_min_V", "fit_max_V", "gca_valid", "carrier_type",
                                     "technique", "reported_method", "model_evidence", "source_type", "source_location",
                                     "current_sign_convention", "voltage_sign_convention",
                                     "current_measurement_status", "max_gate_to_drain_ratio",
                                     "severe_gate_to_drain_ratio", "saturation_valid")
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
                "mu_4pp_diagnostic": ext.get("mu_4pp_hofstein_median"),
                "mu_4pp_recommended": (db.get("value") if db.get("estimate_id") == "fet.4pp_hofstein" else None),
                "computationally_calculable": ext.get("computationally_calculable_4pp", bool(report["estimates"])),
                "scientifically_recommendable": (ext.get("scientifically_recommendable_4pp", False)
                                                 if "probe_quality" in ext else report["recommended_estimate_id"] is not None),
                "recommended_estimate_id": report["recommended_estimate_id"],
                "corrected_mu": db.get("value"),
                "corrected_method": db.get("method"),
                "reported_mu": ((report.get("reported") or {}).get("mobility_cm2_Vs",
                                (report.get("reported") or {}).get("value_cm2_Vs"))),
                "input_validity": report.get("input_validity"),
                "measurement_reliability": report.get("measurement_reliability"),
                "model_applicability": report.get("model_applicability"),
                "extraction_validity": report.get("extraction_validity"),
                "reported_value_consistency": report.get("reported_value_consistency"),
                "uncertainty_assessment": report.get("uncertainty_assessment"),
                "database_eligibility": report.get("database_eligibility"),
                "reported_extracted_ratio": (report.get("reported_value_assessment") or {}).get("ratio"),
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
            Path.cwd() / (src.stem + "_out.csv")
        return _run_batch(src, out)
    if args.command == "assess":
        return assess_files(args.input, args.output, assess_record, "fetcheck", __version__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
