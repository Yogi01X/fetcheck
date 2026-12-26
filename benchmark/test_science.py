import csv
import json
from pathlib import Path

import pytest
from fetcheck.record import assess_record
from fetcheck.cli import _run_batch

EX = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("device", ["2p", "4pp"])
@pytest.mark.parametrize("case", ["clean", "leak", "outside", "invalid", "missing"])
def test_gate_current(device, case):
    r = json.loads((EX / ("record_" + device + ".json")).read_text())
    c = next(iter(r["curves"].values()))
    r["analysis_options"]["fit_range_V"] = [-100, -20]
    if case != "missing":
        c["ig_A"] = [i * (0.45 if case == "leak" or
                         (case == "outside" and v > -20) else 0.0)
                     for v, i in zip(c["vg_V"], c["ids_A"])]
    if case == "invalid":
        c["ig_A"][5] = None
    before = json.dumps(r)
    z = assess_record(r)
    assert json.dumps(r) == before
    if case == "invalid":
        assert z["input_validity"] == "INVALID"
        assert not z["recommended_estimate_id"]
    elif case == "leak":
        assert z["estimates"] and z["verdict"] in ("UNRELIABLE", "CAUTION")
        assert not z["corrected"] and not z["recommended_estimate_id"]
        assert all(not item["eligible"] for item in z["estimates"])
        assert any("leak" in t["id"] and t["flag"] in ("WARN", "FAIL") for t in z["checks"])
    elif case == "missing":
        assert any("leak" in t["id"] and t["flag"] == "NOTE" for t in z["checks"])
    else:
        assert z["recommended_estimate_id"] and z["verdict"] == "PASS"


@pytest.mark.parametrize("device", ["2p", "4pp"])
def test_six_device_csv(tmp_path, device):
    with (EX / "demo_batch.csv").open() as stream:
        row = next(csv.DictReader(stream))
    record = json.loads((EX / ("record_" + device + ".json")).read_text())
    curve = next(iter(record["curves"].values()))
    row.update(technique="fet_" + device, d4p_cm=0.054)
    extra = ["vp1_V", "vp2_V", "probe_saturation"] if device == "4pp" else []
    source = tmp_path / "devices.csv"
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        for idx in range(6):
            file = tmp_path / ("%d.csv" % idx)
            with file.open("w", newline="") as out:
                data = csv.writer(out)
                data.writerow(["vg_V", "ids_A", "IG_A"] + extra)
                for j, (v, i) in enumerate(zip(curve["vg_V"], curve["ids_A"])):
                    data.writerow([v, i, i * (0.45 if idx == 5 else 0)] + [curve[k][j] for k in extra])
            writer.writerow(dict(row, label=str(idx), curve_file=file.name))
    result = tmp_path / "reports.csv"
    _run_batch(source, result)
    with result.open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 6 and all(r["corrected_mu"] for r in rows[:5])
    assert not rows[5]["corrected_mu"] and rows[5]["verdict"] != "PASS"


def test_window_leakage_zero_ids_and_ratio_preserved():
    import numpy as np
    from fetcheck.record import _window_leakage

    mask = np.array([True, True])
    res = _window_leakage({"ids_A": np.array([0.0, 1.0]), "ig_A": np.array([0.0, 0.0])}, mask, {})
    assert res["status"] == "CAUTION"
    assert "Undefined IG/IDS" in res["reason"]
    assert res["has_zero_ids_in_window"] is True

    res2 = _window_leakage({"ids_A": np.array([0.0, 1.0]), "ig_A": np.array([0.0, 0.45])}, mask, {})
    assert res2["status"] == "UNRELIABLE"
    assert res2["result"] == "severe_gate_leakage_gca_invalid"
    assert res2["max_abs_ig_over_ids"] >= 0.45
    assert "severe leakage" in res2["reason"].lower()
    assert "undefined ig/ids" in res2["reason"].lower()
    assert res2["has_zero_ids_in_window"] is True


def test_custom_max_gate_to_drain_ratio_via_csv(tmp_path):
    with (EX / "demo_batch.csv").open() as stream:
        base_row = next(csv.DictReader(stream))
    record = json.loads((EX / "record_2p.json").read_text())
    curve = next(iter(record["curves"].values()))
    curve_file = tmp_path / "leak.csv"
    with curve_file.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["vg_V", "ids_A", "IG_A"])
        for v, i in zip(curve["vg_V"], curve["ids_A"]):
            writer.writerow([v, i, i * 0.45])

    fieldnames = list(base_row) + [k for k in ("technique", "max_gate_to_drain_ratio") if k not in base_row]
    source = tmp_path / "devices.csv"
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(dict(base_row, label="strict", technique="fet_2p",
                             curve_file=curve_file.name, max_gate_to_drain_ratio="0.01"))
        writer.writerow(dict(base_row, label="relaxed", technique="fet_2p",
                             curve_file=curve_file.name, max_gate_to_drain_ratio="0.5"))
    result = tmp_path / "reports.csv"
    _run_batch(source, result)
    with result.open() as stream:
        rows = {r["label"]: r for r in csv.DictReader(stream)}
    assert not rows["strict"]["corrected_mu"] and rows["strict"]["verdict"] != "PASS"
    assert rows["relaxed"]["corrected_mu"]


def test_ambiguous_gate_current_columns_fail_cleanly(tmp_path):
    with (EX / "demo_batch.csv").open() as stream:
        base_row = next(csv.DictReader(stream))
    curve_file = tmp_path / "ambig.csv"
    with curve_file.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["vg_V", "ids_A", "ig_A", "gate_current_a"])
        writer.writerow([-40.0, -1e-5, 0.0, 0.0])
    fieldnames = list(base_row) + ([k for k in ("technique",) if k not in base_row])
    source = tmp_path / "devices.csv"
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(dict(base_row, label="ambig", technique="fet_2p",
                             curve_file=curve_file.name))
    result = tmp_path / "reports.csv"
    _run_batch(source, result)
    with result.open() as stream:
        rows = {r["label"]: r for r in csv.DictReader(stream)}
    assert rows["ambig"]["verdict"] == "INVALID DATA"
    assert not rows["ambig"]["corrected_mu"]


def test_2p_saturation_leakage_blocks_recommendation():
    r = json.loads((EX / "record_2p.json").read_text())
    lin_curve = r["curves"].pop("transfer_linear")
    r["curves"]["transfer_saturation"] = {
        "vg_V": lin_curve["vg_V"],
        "ids_A": lin_curve["ids_A"],
        "ig_A": [i * 0.45 for i in lin_curve["ids_A"]],
        "vds_V": -60.0,
    }
    r["analysis_options"]["saturation_valid"] = True
    r["analysis_options"]["fit_range_sat"] = [-100, -20]
    z = assess_record(r)
    assert any("leak" in t["id"] and t["flag"] in ("WARN", "FAIL") for t in z["checks"])
    assert not z["recommended_estimate_id"]


def test_window_leakage_zero_ids_alone_and_with_severe_leakage():
    import numpy as np
    from fetcheck.record import _window_leakage

    mask = np.array([True, True, True])
    # Zero IDS alone with tiny leakage on non-zero points
    res_zero = _window_leakage({"ids_A": [0.0, -1e-3, -2e-3], "ig_A": [1e-12, 1e-9, 1e-9]}, mask, {})
    assert res_zero["status"] == "CAUTION"
    assert res_zero["has_zero_ids_in_window"] is True
    assert res_zero["reason"] == "Undefined IG/IDS in selected window."

    # Zero IDS combined with severe leakage on non-zero points preserves leakage verdict/reason
    res_both = _window_leakage({"ids_A": [0.0, -1e-3, -2e-3], "ig_A": [1e-12, 0.5e-3, 1.0e-3]}, mask, {"max_gate_to_drain_ratio": 0.01})
    assert res_both["status"] == "UNRELIABLE"
    assert res_both["result"] == "severe_gate_leakage_gca_invalid"
    assert res_both["max_abs_ig_over_ids"] > 0.01
    assert res_both["has_zero_ids_in_window"] is True
    assert "severe leakage" in res_both["reason"].lower() and "undefined ig/ids" in res_both["reason"].lower()


@pytest.mark.parametrize("limit,expect_recommended", [("0.5", True), ("0.1", False)])
def test_custom_gate_ratio_via_csv(tmp_path, limit, expect_recommended):
    with (EX / "demo_batch.csv").open() as stream:
        row = next(csv.DictReader(stream))
    record = json.loads((EX / "record_2p.json").read_text())
    curve = next(iter(record["curves"].values()))
    curve_file = tmp_path / "curve.csv"
    with curve_file.open("w", newline="") as out:
        data = csv.writer(out)
        data.writerow(["vg_V", "ids_A", "IG_A"])
        for v, i in zip(curve["vg_V"], curve["ids_A"]):
            data.writerow([v, i, i * 0.45])
    source = tmp_path / "devices.csv"
    fieldnames = list(row) + ["technique", "max_gate_to_drain_ratio"]
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(dict(row, label="d1", technique="fet_2p", curve_file=curve_file.name, max_gate_to_drain_ratio=limit))
    result = tmp_path / "out.csv"
    _run_batch(source, result)
    with result.open() as stream:
        out_row = next(csv.DictReader(stream))
    assert bool(out_row["corrected_mu"]) is expect_recommended


def test_ambiguous_gate_current_columns_csv(tmp_path):
    with (EX / "demo_batch.csv").open() as stream:
        row = next(csv.DictReader(stream))
    record = json.loads((EX / "record_2p.json").read_text())
    curve = next(iter(record["curves"].values()))
    curve_file = tmp_path / "ambig.csv"
    with curve_file.open("w", newline="") as out:
        data = csv.writer(out)
        data.writerow(["vg_V", "ids_A", "IG_A", "gate_current_A"])
        for v, i in zip(curve["vg_V"], curve["ids_A"]):
            data.writerow([v, i, 0.0, 0.0])
    source = tmp_path / "devices.csv"
    fieldnames = list(row) + ["technique"]
    with source.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(dict(row, label="amb", technique="fet_2p", curve_file=curve_file.name))
    result = tmp_path / "out.csv"
    _run_batch(source, result)
    with result.open() as stream:
        out_row = next(csv.DictReader(stream))
    assert out_row["verdict"] == "INVALID DATA"


def test_2p_saturation_with_leakage():
    r = json.loads((EX / "record_2p.json").read_text())
    c = dict(r["curves"].pop("transfer_linear"))
    c["ig_A"] = [i * 0.45 for i in c["ids_A"]]
    r["curves"]["transfer_saturation"] = c
    r["analysis_options"].update(fit_range_saturation_V=[-100, -20], saturation_valid=True)
    z = assess_record(r)
    assert z["verdict"] == "UNRELIABLE"
    assert not z["recommended_estimate_id"]
    assert any("leak" in t["id"] and t["flag"] == "FAIL" for t in z["checks"])


@pytest.mark.parametrize("device", ["2p", "4pp"])
@pytest.mark.parametrize(
    "ratio,expected_verdict,expected_flag",
    [
        (0.05, "CAUTION", "WARN"),
        (0.45, "UNRELIABLE", "FAIL"),
    ],
)
def test_two_tier_gate_leakage_verdicts(device, ratio, expected_verdict, expected_flag):
    r = json.loads((EX / f"record_{device}.json").read_text())
    c = next(iter(r["curves"].values()))
    r["analysis_options"]["fit_range_V"] = [-100, -20]
    c["ig_A"] = [i * ratio for i in c["ids_A"]]
    z = assess_record(r)
    assert z["verdict"] == expected_verdict
    assert z["recommended_estimate_id"] is None
    assert z["corrected"] is None
    assert any("leak" in t["id"] and t["flag"] == expected_flag for t in z["checks"])


def test_sci_002_f_fit_range_alias_conflict_and_equal():
    base = json.loads((EX / "record_4pp.json").read_text())
    curve = base["curves"]["transfer_4pp"]
    curve["ig_A"] = [0.45 * i if v > -50 else 0.0 for v, i in zip(curve["vg_V"], curve["ids_A"])]

    conflict = json.loads(json.dumps(base))
    conflict["analysis_options"]["fit_range_V"] = [-100, -20]
    conflict["options"] = {"fit_range_4pp": [-100, -50]}
    res_conflict = assess_record(conflict)
    assert res_conflict["input_validity"] == "INVALID"
    assert res_conflict["verdict"] == "INVALID DATA"
    assert not res_conflict["recommended_estimate_id"]

    equal = json.loads(json.dumps(base))
    equal["analysis_options"]["fit_range_V"] = [-100, -50]
    equal["options"] = {"fit_range_4pp": [-100, -50]}
    res_equal = assess_record(equal)
    assert res_equal["input_validity"] == "VALID"
    assert res_equal["verdict"] == "PASS"
    assert res_equal["recommended_estimate_id"] == "fet.4pp_hofstein"

    inferred_conflict = json.loads(json.dumps(base))
    inferred_conflict["measurement"].pop("technique", None)
    inferred_conflict["analysis_options"]["fit_range_V"] = [-100, -20]
    inferred_conflict["options"] = {"fit_range_4pp": [-100, -50]}
    res_inferred_conflict = assess_record(inferred_conflict)
    assert res_inferred_conflict["input_validity"] == "INVALID"
    assert res_inferred_conflict["verdict"] == "INVALID DATA"
    assert not res_inferred_conflict["recommended_estimate_id"]

    inferred_equal = json.loads(json.dumps(base))
    inferred_equal["measurement"].pop("technique", None)
    inferred_equal["analysis_options"]["fit_range_V"] = [-100, -50]
    inferred_equal["options"] = {"fit_range_4pp": [-100, -50]}
    res_inferred_equal = assess_record(inferred_equal)
    assert res_inferred_equal["input_validity"] == "VALID"
    assert res_inferred_equal["verdict"] == "CAUTION"
    assert res_inferred_equal["recommended_estimate_id"] == "fet.4pp_hofstein"
    assert any(c["id"] == "fet.technique" and c["flag"] == "NOTE" for c in res_inferred_equal["checks"])
    assert any(c["id"] == "fet.leakage_4pp" and c["flag"] == "OK" for c in res_inferred_equal["checks"])

    canonical_only = json.loads(json.dumps(base))
    canonical_only["measurement"].pop("technique", None)
    canonical_only["analysis_options"].pop("fit_range_V", None)
    canonical_only["options"] = {"fit_range_4pp": [-100, -50]}
    res_canonical = assess_record(canonical_only)
    assert res_canonical["input_validity"] == "VALID"
    assert res_canonical["verdict"] == "CAUTION"
    assert res_canonical["recommended_estimate_id"] == "fet.4pp_hofstein"
    assert any(c["id"] == "fet.technique" and c["flag"] == "NOTE" for c in res_canonical["checks"])
    assert any(c["id"] == "fet.leakage_4pp" and c["flag"] == "OK" for c in res_canonical["checks"])


@pytest.mark.parametrize("order", ["leak_first", "clean_first"])
def test_duplicate_ig_csv_headers_rejected(tmp_path, order):
    with (EX / "demo_batch.csv").open(encoding="utf-8") as stream:
        base_row = next(csv.DictReader(stream))
    record = json.loads((EX / "record_2p.json").read_text(encoding="utf-8"))
    curve = next(iter(record["curves"].values()))
    curve_file = tmp_path / f"dup_{order}.csv"
    with curve_file.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["vg_V", "ids_A", "ig_A", "ig_A"])
        for v, i in zip(curve["vg_V"], curve["ids_A"]):
            leak = i * 0.45
            cols = [leak, 0.0] if order == "leak_first" else [0.0, leak]
            writer.writerow([v, i] + cols)
    fieldnames = list(base_row) + [k for k in ("technique",) if k not in base_row]
    source = tmp_path / f"devices_{order}.csv"
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(dict(base_row, label=f"dup_{order}", technique="fet_2p",
                             curve_file=curve_file.name))
    result = tmp_path / f"out_{order}.csv"
    _run_batch(source, result)
    with result.open(encoding="utf-8") as stream:
        rows = {r["label"]: r for r in csv.DictReader(stream)}
    assert rows[f"dup_{order}"]["verdict"] == "INVALID DATA"
    assert not rows[f"dup_{order}"]["corrected_mu"]


def test_mixed_batch_vs_assess_parity(tmp_path):
    with (EX / "demo_batch.csv").open(encoding="utf-8") as stream:
        base_row = next(csv.DictReader(stream))
    r2 = json.loads((EX / "record_2p.json").read_text())
    r4 = json.loads((EX / "record_4pp.json").read_text())
    c2 = r2["curves"]["transfer_linear"]
    c4 = r4["curves"]["transfer_4pp"]

    def _write_curve(name, vg, ids, ig, vp1=None, vp2=None):
        p = tmp_path / name
        with p.open("w", newline="", encoding="utf-8") as out:
            w = csv.writer(out)
            cols = ["vg_V", "ids_A", "ig_A"] + (["vp1_V", "vp2_V"] if vp1 is not None else [])
            w.writerow(cols)
            for idx in range(len(vg)):
                vals = [vg[idx], ids[idx], ig[idx]]
                if vp1 is not None:
                    vals += [vp1[idx], vp2[idx]]
                w.writerow(vals)
        return p.name

    f_lin = _write_curve("lin.csv", c2["vg_V"], c2["ids_A"], [0.0] * len(c2["vg_V"]))
    f_sat = _write_curve("sat.csv", c2["vg_V"], c2["ids_A"], [0.0] * len(c2["vg_V"]))
    f_4pp = _write_curve("4pp.csv", c4["vg_V"], c4["ids_A"], [0.0] * len(c4["vg_V"]), c4["vp1_V"], c4["vp2_V"])
    f_leak = _write_curve("leak.csv", c2["vg_V"], c2["ids_A"], [0.45 * i for i in c2["ids_A"]])

    fieldnames = list(base_row) + [
        k for k in ("technique", "d4p_cm", "saturation_valid", "max_gate_to_drain_ratio")
        if k not in base_row
    ]
    batch_rows = [
        dict(base_row, label="dev_01_4pp", technique="fet_4pp", d4p_cm=str(r4["device"]["probe_distance_cm"]),
             regime="linear", curve_file=f_4pp),
        dict(base_row, label="dev_02_sat", technique="fet_2p", regime="saturation",
             saturation_valid="true", vds_V="-60", curve_file=f_sat),
        dict(base_row, label="dev_03_clean", technique="fet_2p", regime="linear", curve_file=f_lin),
        dict(base_row, label="dev_05_leak", technique="fet_2p", regime="linear", curve_file=f_leak),
    ]
    batch_csv = tmp_path / "batch_index.csv"
    with batch_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(batch_rows)

    out_csv = tmp_path / "batch_out.csv"
    from fetcheck.cli import _record_from_row
    _run_batch(batch_csv, out_csv)
    with out_csv.open(encoding="utf-8") as stream:
        got = {row["label"]: row for row in csv.DictReader(stream)}

    for raw in batch_rows:
        single = assess_record(_record_from_row(raw, tmp_path))
        row = got[raw["label"]]
        assert row["verdict"] == single["verdict"]
        single_mu = "" if not single["corrected"] else str(single["corrected"]["value"])
        assert row["corrected_mu"] == single_mu

    assert got["dev_01_4pp"]["verdict"] in ("PASS", "CAUTION")
    assert got["dev_01_4pp"]["recommended_estimate_id"] == "fet.4pp_hofstein"
    assert got["dev_01_4pp"]["corrected_mu"]
    assert got["dev_05_leak"]["verdict"] == "UNRELIABLE"
    assert not got["dev_05_leak"]["corrected_mu"]


def test_default_output_never_writes_to_input_dir(tmp_path, monkeypatch):
    from fetcheck import cli

    input_dir = tmp_path / "input"
    work_dir = tmp_path / "work"
    input_dir.mkdir()
    work_dir.mkdir()

    rec_copy = input_dir / "record_2p.json"
    rec_copy.write_text((EX / "record_2p.json").read_text(encoding="utf-8"), encoding="utf-8")
    csv_copy = input_dir / "demo_batch.csv"
    csv_copy.write_text((EX / "demo_batch.csv").read_text(encoding="utf-8"), encoding="utf-8")
    curve_copy = input_dir / "synthetic_linear.csv"
    curve_copy.write_text((EX / "synthetic_linear.csv").read_text(encoding="utf-8"), encoding="utf-8")
    before = sorted(p.name for p in input_dir.iterdir())

    monkeypatch.chdir(work_dir)
    assert cli.main(["assess", str(rec_copy)]) == 0
    assert cli.main(["batch", str(csv_copy)]) == 0

    after = sorted(p.name for p in input_dir.iterdir())
    assert after == before
    assert (work_dir / "reports" / "record_2p.report.json").exists()
    assert (work_dir / "demo_batch_out.csv").exists()


def test_readme_quickstart_commands_exit_zero(tmp_path):
    from fetcheck import cli

    assert cli.main(["check"]) == 0
    assert cli.main(["assess", str(EX / "record_2p.json"), "-o", str(tmp_path / "report.json")]) == 0
    assert cli.main(["batch", str(EX / "demo_batch.csv"), "-o", str(tmp_path / "batch_out.csv")]) == 0
    assert (tmp_path / "report.json").exists()
    assert (tmp_path / "batch_out.csv").exists()
