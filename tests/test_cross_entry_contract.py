import csv
import json

import pytest

from evaluation.run_recheck_20261216_fetcheck import case
from fetcheck import cli
from fetcheck.record import assess_record


def _write_curve(path, record):
    curve = record["curves"]["transfer_4pp"]
    fields = ["vg_V", "ids_A", "vp1_V", "vp2_V"] + (["probe_saturation"] if "probe_saturation" in curve else [])
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for values in zip(*(curve[key] for key in fields)):
            writer.writerow(dict(zip(fields, values)))


def _batch_row(name, record):
    device = record["device"]["geometry"]
    options = record["analysis_options"]
    return {
        "label": name, "technique": "fet_4pp",
        "L_cm": device["channel_length_cm"], "W_cm": device["channel_width_cm"],
        "Ci_F_cm2": record["device"]["gate_capacitance_F_cm2"],
        "d4p_cm": record["device"]["probe_distance_cm"],
        "vds_V": record["measurement"]["bias"]["drain_V"],
        "vth_V": options["threshold_V"], "carrier_type": options["carrier_type"],
        "gca_valid": "true", "fit_min_V": -100, "fit_max_V": -10,
        "regime": record["measurement"]["regime"],
        "temperature_K": record["measurement"]["temperature_K"],
        "scan_rate_V_s": record["measurement"]["scan_rate_V_s"],
        "hysteresis_direction": record["measurement"]["hysteresis_direction"],
        "reported_mu": record["reported"]["value_cm2_Vs"],
        "reported_method": record["reported"]["method"],
        "model_evidence": options["model_evidence"],
        "source_type": record["source"]["type"], "source_location": record["source"]["location"],
        "current_sign_convention": options.get("current_sign_convention", "physics"),
        "curve_file": name + ".csv",
    }


@pytest.mark.parametrize("name", ["4pp", "4pp_current", "4pp_sign_mix", "4pp_invert", "4pp_flat", "4pp_one", "4pp_drop"])
def test_python_json_cli_and_csv_have_identical_decisions(name, tmp_path):
    record = case(name)
    api = assess_record(record)
    source = tmp_path / (name + ".json")
    source.write_text(json.dumps(record), encoding="utf-8")
    json_output = tmp_path / (name + ".report.json")
    assert cli.main(["assess", str(source), "-o", str(json_output)]) == 0
    json_report = json.loads(json_output.read_text(encoding="utf-8"))
    for key in ("verdict", "database_eligibility", "recommended_estimate_id", "corrected"):
        assert json_report[key] == api[key]

    _write_curve(tmp_path / (name + ".csv"), record)
    batch_input = tmp_path / (name + ".batch.csv")
    row = _batch_row(name, record)
    with batch_input.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    batch_output = tmp_path / (name + ".out.csv")
    assert cli.main(["batch", str(batch_input), "-o", str(batch_output)]) == 0
    with batch_output.open(newline="", encoding="utf-8") as stream:
        csv_report = next(csv.DictReader(stream))
    assert csv_report["verdict"] == api["verdict"]
    assert csv_report["database_eligibility"] == api["database_eligibility"]
    assert csv_report["recommended_estimate_id"] == (api["recommended_estimate_id"] or "")
    assert csv_report["corrected_mu"] == ("" if api["corrected"] is None else str(api["corrected"]["value"]))
    assert float(csv_report["mu_4pp_diagnostic"]) == pytest.approx(api["extracted"]["mu_4pp_hofstein_median"])
    if api["recommended_estimate_id"] is None:
        assert csv_report["mu_4pp_recommended"] == ""
        assert csv_report["scientifically_recommendable"] == "False"
    else:
        assert float(csv_report["mu_4pp_recommended"]) == pytest.approx(api["corrected"]["value"])
        assert csv_report["scientifically_recommendable"] == "True"
