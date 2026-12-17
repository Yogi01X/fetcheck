"""Generate complete-evidence SYNTHETIC record examples without changing P0 fixtures."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ancillary(record):
    curve = record["curves"][next(iter(record["curves"]))]
    curve["ig_A"] = [0.0] * len(curve["vg_V"])
    curve["vg_reverse_V"] = curve["vg_V"][::-1]
    curve["ids_reverse_A"] = curve["ids_A"][::-1]
    record["sweep_rate_series"] = [
        {"rate_V_s": 1.0, "vg_V": curve["vg_V"], "ids_A": curve["ids_A"]},
        {"rate_V_s": 5.0, "vg_V": curve["vg_V"], "ids_A": curve["ids_A"]},
    ]
    record["bias_series"] = {
        "field_V_mm": [0.1, 0.2, 0.3],
        "mobility_cm2_Vs": [3.4, 3.4, 3.4],
    }
    options = record["analysis_options"]
    vlo, vhi = options["fit_range_V"]
    options.update({
        "fit_window_ranges_V": [[vlo, vhi], [vlo + 0.15 * (vhi - vlo), vhi - 0.15 * (vhi - vlo)]],
        "threshold_candidates_V": [options["threshold_V"] - 2, options["threshold_V"], options["threshold_V"] + 2],
        "n_bootstrap": 200,
        "bootstrap_seed": 42,
        "current_resolution_A": 1e-12,
        "current_noise_A": 1e-13,
    })
    record["source"]["type"] = "synthetic_complete_evidence"
    record["source"]["limitations"] = "Synthetic implementation test only; not literature validation or device replication."


def main():
    record = json.loads((HERE / "record_2p.json").read_text(encoding="utf-8"))
    ancillary(record)
    record["record_id"] = "synthetic_fet_linear_complete_evidence"
    record["reported"].update({
        "quantity": "effective_mobility", "method": "2P_effective",
        "comparable_estimate_id": "fet.2p_effective", "unit": "cm2_Vs",
        "standard_uncertainty_cm2_Vs": 0.1,
        "conditions": {"temperature_K": 295, "drain_V": -0.3, "gate_V": [-100, -10]},
    })
    (HERE / "record_2p_diagnostics.json").write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    record = json.loads((HERE / "record_4pp.json").read_text(encoding="utf-8"))
    ancillary(record)
    record["record_id"] = "synthetic_fet_4pp_complete_evidence"
    record["analysis_options"].update({
        "probe_voltage_resolution_V": [1e-8, 1e-8],
        "probe_voltage_noise_V": [1e-9, 1e-9],
        "threshold_uncertainty_V": 0.01,
        "probe_spacing_uncertainty_cm": 1e-5,
        "probe_input_resistance_ohm": 1e12,
        "current_detection_limit_A": 1e-12,
        "current_measurement_status": "measured",
        "mobility_standard_uncertainty_cm2_Vs": 0.05,
    })
    record["reported"].update({
        "quantity": "mobility", "method": "4PP_Hofstein",
        "comparable_estimate_id": "fet.4pp_hofstein", "unit": "cm2_Vs",
        "standard_uncertainty_cm2_Vs": 0.1,
        "conditions": {"temperature_K": 295, "drain_V": -0.3, "gate_V": [-100, -10]},
    })
    (HERE / "record_4pp_diagnostics.json").write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Wrote synthetic complete-evidence 2P and 4PP examples; P0 fixtures unchanged.")


if __name__ == "__main__":
    main()
