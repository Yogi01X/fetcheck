"""Database regression tests: no false certification and no non-finite outputs."""
import copy
import json
from pathlib import Path
import sys
import numpy as np
import pytest

import os
if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import assess_record, synth, mobility
from fetcheck._report import validate_report
from fetcheck.cli import main

def sample():
    vg = np.arange(0., -41., -2.)
    ids, _ = synth.transfer_2p(vg, -3.)
    return {"schema_version": "0.2.0", "record_id": "synthetic",
            "source": {"type": "synthetic"},
            "device": {"geometry": {"channel_length_cm": synth.L2,
                                    "channel_width_cm": synth.W2},
                       "gate_capacitance_F_cm2": synth.CI},
            "measurement": {"technique": "fet_2p", "bias": {"drain_V": -3.},
                            "temperature_K": 295, "scan_rate_V_s": 5,
                            "hysteresis_direction": "clockwise", "regime": "linear"},
            "reported": {"value_cm2_Vs": 5.5},
            "curves": {"transfer_linear": {"vg_V": vg.tolist(), "ids_A": ids.tolist()}},
            "analysis_options": {"gca_valid": True, "carrier_type": "hole",
                                 "threshold_V": synth.VTH, "fit_range_V": [-40, 0]}}

def fpp():
    r = sample()
    vg = np.arange(0., -41., -2.)
    ids, p1, p2, _ = synth.transfer_4pp(vg, -3.)
    r["device"] = {"geometry": {"channel_length_cm": synth.L4, "channel_width_cm": synth.W4},
                   "gate_capacitance_F_cm2": synth.CI, "probe_distance_cm": synth.D4P}
    r["measurement"]["technique"] = "fet_4pp"
    r["curves"] = {"transfer_4pp": {"vg_V": vg.tolist(), "ids_A": ids.tolist(),
                                   "vp1_V": p1.tolist(), "vp2_V": p2.tolist(),
                                   "probe_saturation": [False]*len(vg)}}
    # The inherited 2P fixture reports 5.5; use the actual 4PP forward anchor.
    r["reported"]["value_cm2_Vs"] = float(np.median(synth.mu_true(synth.VTH - vg)))
    return r

def test_canonical_record_and_input_immutability():
    r = sample()
    old = copy.deepcopy(r)
    report = assess_record(r)
    assert r == old
    assert report["corrected"]["quantity"] == "effective_mobility"
    assert report["corrected"]["method"] == "2P_linear_fit_x_reliability"
    assert len(report["estimates"]) == 2
    assert report["provenance"]["input_sha256"] == assess_record(r)["provenance"]["input_sha256"]
    validate_report(report)

def test_no_curve_never_passes_or_relabels_original():
    r = sample()
    r.pop("curves")
    report = assess_record(r)
    assert report["verdict"] == "INSUFFICIENT DATA"
    assert report["corrected"] is None
    assert report["reported"] == r["reported"]

def test_empty_is_missing_not_unreliable():
    assert assess_record({})["verdict"] == "INSUFFICIENT DATA"

@pytest.mark.parametrize("value", [float("nan"),float("inf"),0,-1,True])
def test_invalid_capacitance_is_not_accepted(value):
    r = sample()
    r["device"]["gate_capacitance_F_cm2"] = value
    report = assess_record(r)
    assert report["verdict"] == "INVALID DATA"
    assert report["corrected"] is None
    json.dumps(report, allow_nan=False)

@pytest.mark.parametrize("mutate", ["duplicates","branches","mismatch","nan"])
def test_invalid_curve_isolated(mutate):
    r = sample()
    c = r["curves"]["transfer_linear"]
    if mutate == "duplicates": c["vg_V"][1] = c["vg_V"][0]
    if mutate == "branches": c["vg_V"][1] = 2
    if mutate == "mismatch": c["ids_A"].pop()
    if mutate == "nan": c["ids_A"][0] = float("nan")
    assert assess_record(r)["verdict"] == "INVALID DATA"

def test_missing_or_incompatible_model():
    r = sample()
    r["analysis_options"].pop("gca_valid")
    report = assess_record(r)
    assert report["applicability"] == "UNKNOWN"
    assert report["corrected"] is None
    assert all(not e["eligible"] for e in report["estimates"])
    r["analysis_options"]["gca_valid"] = False
    assert assess_record(r)["verdict"] == "NOT APPLICABLE"
    r["measurement"]["technique"] = "oect"
    assert assess_record(r)["verdict"] == "NOT APPLICABLE"

def test_no_hardcoded_voltage_window():
    r = sample()
    r["analysis_options"].pop("fit_range_V")
    report = assess_record(r)
    assert report["corrected"] is None
    assert report["verdict"] == "INSUFFICIENT DATA"

def test_outside_fit_window_is_structured_error():
    r = sample()
    r["analysis_options"]["fit_range_V"] = [100,200]
    assert assess_record(r)["verdict"] == "INVALID DATA"

def test_four_probe_recovers_model_on_valid_window():
    r = fpp()
    report = assess_record(r)
    assert report["corrected"]["method"] == "4PP_Hofstein"
    expected = float(np.median(synth.mu_true(synth.VTH - np.array(r["curves"]["transfer_4pp"]["vg_V"]))))
    assert report["corrected"]["value"] == pytest.approx(expected, rel=1e-10)
    assert report["verdict"] == "PASS"
    validate_report(report)

def test_all_saturated_points_never_give_nan_recommendation():
    r = fpp()
    r["curves"]["transfer_4pp"]["probe_saturation"] = [True]*21
    report = assess_record(r)
    assert report["corrected"] is None
    assert report["verdict"] == "UNRELIABLE"
    json.dumps(report, allow_nan=False)

def test_reference_field_is_opt_in_and_applied():
    r = fpp()
    r["analysis_options"]["pinchoff_field_V_mm"] = .01
    report = assess_record(r)
    assert report["corrected"] is None
    assert any(c["id"]=="fet.reference_field" and c["flag"]=="WARN" for c in report["checks"])

def test_multibias_criterion_connected():
    r = sample()
    r["bias_series"] = {"field_V_mm":[1,2,3], "mobility_cm2_Vs":[1,2,3]}
    report = assess_record(r)
    assert any(c["id"]=="fet.bias_dependence" and c["flag"]=="FAIL" for c in report["checks"])

def test_canonical_alias_conflict_does_not_silently_override():
    r = sample()
    r["device"]["L_cm"] = 100
    assert assess_record(r)["verdict"] == "INVALID DATA"

def test_cli_output_path_and_invalid_file_isolation(tmp_path):
    source = tmp_path/"records"; source.mkdir()
    (source/"good.json").write_text(json.dumps(sample()), encoding="utf-8")
    (source/"bad.json").write_text('{"record_id":"bad","device": NaN}', encoding="utf-8")
    out = tmp_path/"results"
    assert main(["assess",str(source),"-o",str(out)]) == 1
    assert (out/"good.report.json").exists()
    assert json.loads((out/"bad.report.json").read_text())["verdict"] == "INVALID DATA"
    target = tmp_path/"exact.json"
    assert main(["assess",str(source/"good.json"),"-o",str(target)]) == 0
    assert target.exists()

def test_cli_record_id_cannot_escape_output(tmp_path):
    r = sample(); r["record_id"] = "../outside"
    src = tmp_path/"input.json"; src.write_text(json.dumps(r))
    out = tmp_path/"reports"
    main(["assess",str(src),"-o",str(out)])
    assert (out/"input.report.json").exists()
    assert not (tmp_path/"outside.report.json").exists()

def test_batch_csv_exports_independent_admission_dimensions(tmp_path):
    r = sample()
    curve = r["curves"]["transfer_linear"]
    (tmp_path/"curve.csv").write_text(
        "vg_V,ids_A\n" + "\n".join(f"{v},{i}" for v, i in zip(curve["vg_V"], curve["ids_A"])),
        encoding="utf-8")
    (tmp_path/"records.csv").write_text(
        "label,L_cm,W_cm,Ci_F_cm2,vds_V,vth_V,reported_mu,regime,temperature_K,"
        "scan_rate_V_s,hysteresis_direction,curve_file,fit_min_V,fit_max_V,gca_valid,carrier_type\n"
        f"batch,{synth.L2},{synth.W2},{synth.CI},-3,{synth.VTH},5.5,linear,295,5,none,curve.csv,-40,0,true,hole\n",
        encoding="utf-8")
    output = tmp_path/"out.csv"
    assert main(["batch", str(tmp_path/"records.csv"), "-o", str(output)]) == 0
    import csv
    row = next(csv.DictReader(output.open(encoding="utf-8")))
    for key in ("input_validity", "measurement_reliability", "model_applicability",
                "extraction_validity", "reported_value_consistency",
                "uncertainty_assessment", "database_eligibility", "reported_extracted_ratio"):
        assert key in row
    assert row["database_eligibility"] in {
        "ACCEPTED", "CONDITIONAL", "REVIEW_REQUIRED", "REJECTED", "INSUFFICIENT_EVIDENCE"}


def test_schema_from_installed_package():
    from importlib.resources import files
    from jsonschema import Draft202012Validator
    schema = json.loads(files("fetcheck").joinpath("schemas/report.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    for r in [sample(), fpp(), {}, {"device": {"Ci_F_cm2": float("nan")}}]:
        Draft202012Validator(schema).validate(assess_record(r))
