"""Demo: assess one mock literature record through the database pipeline API.

The transfer curve is read from output/synthetic_transfer.csv produced by
validate_synthetic.py (SYNTHETIC data, run that script first). The record
mimics a literature extraction entry: small-L/W 2P device, a high
'reported' mobility, and incomplete measurement metadata. The report shows
how fetcheck flags such an entry and supplies a corrected mobility for the
database (mu_eff = r * mu_fit).

Rerun:  python literature_record_demo.py
Output: output/mock_record.json, output/mock_record.report.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import assess_record  # noqa: E402

HERE = Path(__file__).resolve().parent
csv_path = HERE / "output" / "synthetic_transfer.csv"
if not csv_path.exists():
    sys.exit("run validate_synthetic.py first to produce "
             f"{csv_path}")

data = np.genfromtxt(csv_path, delimiter=",", names=True)

record = {
    "record_id": "MOCK2024_fig2a",
    "source": {"doi": "10.0000/mock.2024", "journal": "Mock J.", "year": 2024},
    "material": "mock tin perovskite (SYNTHETIC DEMO DATA)",
    "device": {"architecture": "BGBC", "L_cm": 100e-4, "W_cm": 0.10,
               "Ci_F_cm2": 11.5e-9, "dielectric": "SiO2 300 nm"},
    "measurement": {"technique": "fet_2p", "regime": "linear", "vds_V": -3.0,
                    "scan_rate_V_s": None, "temperature_K": 295,
                    "hysteresis_direction": None},
    "reported": {"mobility_cm2_Vs": 5.5, "method": "2P_saturation"},
    "curves": {
        "transfer_lin": {"vg_V": data["vg_V"].tolist(),
                         "ids_A": data["ids_2p_A"].tolist(),
                         "vds_V": -3.0}
    },
    "options": {"vth_V": 80.0, "fit_range_lin": [-40.0, 0.0],
                "r_refs": [-40.0, 0.0], "gca_valid": True, "carrier_type": "hole"},
}

with open(HERE / "output" / "mock_record.json", "w", encoding="utf-8") as fh:
    json.dump(record, fh, indent=2, allow_nan=False)

report = assess_record(record)
with open(HERE / "output" / "mock_record.report.json", "w", encoding="utf-8") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, allow_nan=False)

print(json.dumps({k: report[k] for k in
                  ("record_id", "verdict", "n_fail", "n_warn",
                   "extracted", "corrected")}, indent=2))
for c in report["checks"]:
    print(f"  {c['id']}: {c['flag']} - {c['detail']}")
print(f"report written to {HERE / 'output' / 'mock_record.report.json'}")
