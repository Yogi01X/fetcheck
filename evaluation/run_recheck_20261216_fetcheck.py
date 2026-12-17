"""FETCheck-only replay of the 2026-12-16 independent current-sign findings.

This script intentionally does not import HallCheck or Q1D. It preserves the
source reproducer's arithmetic and adds explicit instrument-convention controls.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np

from fetcheck.record import assess_record

ROOT = Path(__file__).resolve().parents[1]


def case(name: str):
    record = json.loads((ROOT / "examples" / "record_4pp.json").read_text(encoding="utf-8"))
    curve = record["curves"]["transfer_4pp"]
    ids = np.asarray(curve["ids_A"], dtype=float)
    if name == "4pp_bias":
        record["measurement"]["bias"]["drain_V"] = 0.3
    elif name == "4pp_type":
        record["measurement"]["technique"] = "fet_2p"
    elif name in ("4pp_zero", "4pp_tiny"):
        curve["vp2_V"] = (np.asarray(curve["vp1_V"]) -
                          (1e-12 if name.endswith("zero") else 1e-8)).tolist()
    elif name == "4pp_current":
        curve["ids_A"] = (-ids).tolist()
    elif name == "4pp_flat":
        curve["ids_A"] = (ids * 0).tolist()
    elif name == "4pp_invert":
        curve["ids_A"] = ids[::-1].tolist()
    elif name == "4pp_sign_mix":
        ids[::2] *= -1
        curve["ids_A"] = ids.tolist()
    elif name == "4pp_one":
        ids[1:] = 0
        curve["ids_A"] = ids.tolist()
    elif name == "4pp_drop":
        ids[::2] = 0
        curve["ids_A"] = ids.tolist()
    elif name == "declared_current_reversed":
        curve["ids_A"] = (-ids).tolist()
        record["analysis_options"]["current_sign_convention"] = "instrument_reversed"
    elif name == "declared_all_reversed":
        curve["ids_A"] = (-ids).tolist()
        curve["vp1_V"] = (-np.asarray(curve["vp1_V"])).tolist()
        curve["vp2_V"] = (-np.asarray(curve["vp2_V"])).tolist()
        curve["vds_V"] = -curve.get("vds_V", record["measurement"]["bias"]["drain_V"])
        record["measurement"]["bias"]["drain_V"] = curve["vds_V"]
        record["analysis_options"]["current_sign_convention"] = "instrument_reversed"
        record["analysis_options"]["voltage_sign_convention"] = "instrument_reversed"
    elif name != "4pp":
        raise ValueError(name)
    return record


def compact(name: str, report: dict):
    estimate = next((item for item in report["estimates"]
                     if item["estimate_id"] == "fet.4pp_hofstein"), None)
    return {
        "case": name,
        "verdict": report["verdict"],
        "database_eligibility": report["database_eligibility"],
        "recommended_estimate_id": report["recommended_estimate_id"],
        "diagnostic_value": None if estimate is None else estimate["value"],
        "eligible": None if estimate is None else estimate["eligible"],
        "quantity": None if estimate is None else estimate["quantity"],
        "blocking": report.get("extracted", {}).get("probe_quality", {}).get(
            "recommendation_blocking_failures", []),
    }


def main():
    names = ["4pp", "4pp_bias", "4pp_type", "4pp_zero", "4pp_current", "4pp_flat",
             "4pp_tiny", "4pp_invert", "4pp_sign_mix", "4pp_one", "4pp_drop",
             "declared_current_reversed", "declared_all_reversed"]
    results = [compact(name, assess_record(case(name))) for name in names]
    for row in results:
        print(json.dumps(row, ensure_ascii=False))
    output = ROOT / "evaluation" / "recheck_20261216_fetcheck_after.json"
    output.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
