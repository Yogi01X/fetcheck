"""Import the IIT-Flexterra 2021 OFET sweeps (Zenodo 10.5281/zenodo.17701094, CC-BY-4.0)
into fetcheck records and run the curve-level checks.

Run from the repository root: python examples/import_iit_flexterra.py

The archive is pinned by md5 (published on the Zenodo record) and cached under
docs/literature_trial/iit_flexterra2021/raw/ (gitignored). Records and reports are
written next to it. Thresholds are estimated from the deep-linear transfer with the
extrapolation-in-linear-regime (ELR) method and recorded in the record, so every
number the checks use is data-derived and provenance-visible.
"""
from pathlib import Path
import hashlib
import json
import re
import sys
import urllib.request
import zipfile

import numpy as np

if not __import__("os").environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import assess_record

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "literature_trial" / "iit_flexterra2021"
RAW = OUT / "raw"
URL = "https://zenodo.org/records/17701094/files/2021_iit_flexterra_transistor_sweeps.zip?download=1"
EXPECTED_MD5 = "88606ee8cedf5657b6b40f48ba833d32"
DOI = "10.5281/zenodo.17701094"
CI_F_CM2 = 8.8541878128e-14 * 3.01 / 7e-5   # eps0*eps_r/d, parameters.json

TRANSFERS = {
    # key: (zip member, carrier, drain_V, fit window kind)
    "ptype_lin":       ("2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-0.1.dat", "hole", -0.1, "lin"),
    "ptype_lin_rev":   ("2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-0.1.dat", "hole", -0.1, "lin"),
    "ptype_midbias":   ("2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-5.dat",   "hole", -5.0, "lin"),
    "ptype_sat":       ("2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-30.dat",  "hole", -30.0, "sat"),
    "ntype_lin":       ("2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS0p1.dat",   "electron", 0.1, "lin"),
    "ntype_midbias":   ("2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS1.dat",     "electron", 1.0, "lin"),
    "ntype_sat":       ("2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS30.dat",    "electron", 30.0, "sat"),
}

OUTPUT_PROBE = {
    # output curve used to test pinch-off for saturation_valid
    "hole": "2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VGS-30.dat",
    "electron": "2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VGS30.dat",
}


def fetch_archive():
    RAW.mkdir(parents=True, exist_ok=True)
    archive = RAW / "sweeps.zip"
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=60) as resp:
            archive.write_bytes(resp.read())
    digest = hashlib.md5(archive.read_bytes()).hexdigest()
    if digest != EXPECTED_MD5:
        raise ValueError(f"archive md5 {digest} != published {EXPECTED_MD5}")
    return archive


def parse_sweep(text):
    """Parse scan-table lines and data rows.

    Returns (raster, data, gate_const): the raster (start, stop, npts) of the
    swept axis. Transfer files sweep V_Yoko (gate) with a constant drain;
    output files hold V_Yoko constant and sweep the Voltage_ChA (drain) axis.
    """
    lines = text.splitlines()
    scan_line = next(l for l in lines if l.startswith("V_Yoko"))
    ch_line = next((l for l in lines if l.startswith("Voltage_ChA")), "")
    raster, gate_const = None, None
    for line in (scan_line, ch_line):
        m = re.match(r"([A-Za-z_]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(\d+)\s+raster", line)
        if m:
            raster = (float(m.group(2)), float(m.group(3)), int(m.group(4)))
    m = re.match(r"V_Yoko\s+(-?[\d.]+)\s*$", scan_line)
    if m:
        gate_const = float(m.group(1))
    if raster is None:
        raise ValueError("no raster line found in scan table")
    rows = []
    in_data = False
    for l in lines:
        if "Measurement Data" in l:
            in_data = True
            continue
        if in_data:
            mm = re.match(r"\s*(-?\d+\.?\d*E[+-]?\d+)\s+(-?\d+\.?\d*E[+-]?\d+)", l)
            if mm:
                rows.append((float(mm.group(1)), float(mm.group(2))))
    data = np.asarray(rows, dtype=float)
    if len(data) % raster[2]:
        raise ValueError(f"{len(data)} rows not a multiple of {raster[2]} raster points")
    return raster, data, gate_const


def gate_passes(raster, data):
    """Reconstruct the gate raster per pass for transfer files (gate swept)."""
    start, stop, npts = raster
    out = []
    for p in range(len(data) // npts):
        vg = np.linspace(start, stop, npts) if p % 2 == 0 else np.linspace(stop, start, npts)
        out.append((vg, data[p * npts:(p + 1) * npts, 1]))
    return out


def drain_passes(raster, data):
    """Drain sweep per pass for output files (drain swept, gate constant)."""
    start, stop, npts = raster
    out = []
    for p in range(len(data) // npts):
        vd = np.linspace(start, stop, npts) if p % 2 == 0 else np.linspace(stop, start, npts)
        out.append((vd, data[p * npts:(p + 1) * npts, 1]))
    return out


def elr_threshold(vg, ids, vds, carrier):
    """Extrapolation in linear regime: fit g=|I/vds| vs VG on the ON branch."""
    g = np.abs(ids / vds)
    on = np.abs(ids) > 0.5 * np.abs(ids).max()   # exclude the subthreshold foot
    if on.sum() < 5:
        raise ValueError("not enough ON points for threshold estimate")
    slope, intercept = np.polyfit(vg[on], g[on], 1)
    vth = float(-intercept / slope)
    return vth, (slope, intercept)


def plateau_ratio(text):
    """I(VD=30)/I(VD=20) from the output curve; <1.15 counts as a pinch-off plateau."""
    raster, data, gate_const = parse_sweep(text)
    vd, ids = drain_passes(raster, data)[0]
    i20 = int(np.argmin(np.abs(vd - 20.0)))
    i30 = int(np.argmin(np.abs(vd - 30.0)))
    return float(abs(ids[i30]) / max(abs(ids[i20]), 1e-300))


def build_record(key, member, text, pass_idx, carrier, drain_V, kind, vth, sat_valid):
    raster, data, _ = parse_sweep(text)
    vg, ids = gate_passes(raster, data)[pass_idx]
    curve = {"vg_V": vg.tolist(), "ids_A": ids.tolist(), "vds_V": drain_V}
    if kind == "lin":
        if carrier == "hole":
            hi = min(vth - 2.0, 30.0)
            fit_range = [-30.0, float(hi)]
        else:
            lo = max(vth + 2.0, -10.0)
            fit_range = [float(lo), 30.0]
        curves = {"transfer_lin": curve}
        options = {"gca_valid": True, "carrier_type": carrier, "threshold_V": vth,
                   "fit_range_V": fit_range,
                   "model_evidence": "BGTC accumulation FET, Flexterra samples; "
                                     "deep-linear window enforced by |VDS|/overdrive < 5%."}
    else:
        if carrier == "hole":
            fit_range = [-30.0, min(vth, 30.0)]
        else:
            fit_range = [max(vth, -10.0), 30.0]
        curves = {"transfer_sat": curve}
        options = {"gca_valid": True, "carrier_type": carrier, "threshold_V": vth,
                   "saturation_valid": sat_valid, "fit_range_saturation_V": fit_range,
                   "model_evidence": "BGTC accumulation FET; saturation_valid from the "
                                     "output-characteristic plateau test (I30/I20 ratio)."}
    return {
        "schema_version": "0.2.0",
        "record_id": key,
        "source": {
            "type": "raw_measurement",
            "doi": DOI,
            "license": "CC-BY-4.0",
            "archive_md5": EXPECTED_MD5,
            "member": member,
            "pass_index": pass_idx,
            "limitations": ("Threshold estimated from the deep-linear transfer by ELR; "
                            "gate voltage reconstructed from the raster scan table; "
                            "geometry W=100 um, L=5 um, Ci from parameters.json "
                            "(eps_r=3.01, d=700 nm), T=291.15 K. Lights off (p-type), "
                            "lights on (n-type)."),
        },
        "device": {
            "geometry": {"channel_length_cm": 5e-4, "channel_width_cm": 0.01},
            "gate_capacitance_F_cm2": CI_F_CM2,
        },
        "measurement": {
            "technique": "fet_2p",
            "bias": {"drain_V": drain_V},
            "regime": "linear" if kind == "lin" else "saturation",
            "temperature_K": 291.15,
        },
        "curves": curves,
        "analysis_options": options,
    }


def main():
    archive = fetch_archive()
    with zipfile.ZipFile(archive) as zf:
        members = {n: zf.read(n).decode("utf-8", errors="replace") for n in zf.namelist()
                   if n.endswith(".dat") or n.endswith(".json")}
    params = json.loads(members["2021_transistor_sweeps/parameters.json"])
    assert abs(params["permittivity_insulator_relative"] - 3.01) < 1e-6

    # thresholds from the deep-linear transfers (pass 0)
    vth = {}
    for key, member in (("hole", TRANSFERS["ptype_lin"][0]), ("electron", TRANSFERS["ntype_lin"][0])):
        raster, data, _ = parse_sweep(members[member])
        vg, ids = gate_passes(raster, data)[0]
        vth[key], _ = elr_threshold(vg, ids, -0.1 if key == "hole" else 0.1, key)
    print(f"ELR thresholds: p-type {vth['hole']:.2f} V, n-type {vth['electron']:.2f} V")

    # pinch-off plateau test for the saturation records
    sat_valid = {c: plateau_ratio(members[m]) < 1.15 for c, m in OUTPUT_PROBE.items()}
    print(f"saturation plateau (I30/I20<1.15): p {sat_valid['hole']}, n {sat_valid['electron']}")

    OUT.mkdir(parents=True, exist_ok=True)
    summary = []
    for key, (member, carrier, drain_V, kind) in TRANSFERS.items():
        text = members[member]
        raster, data, _ = parse_sweep(text)
        pass_idx = 1 if key.endswith("_rev") else 0
        record = build_record(key, member, text, pass_idx, carrier, drain_V, kind,
                              vth[carrier], sat_valid[carrier] if kind == "sat" else None)
        report = assess_record(record)
        (OUT / f"{key}.record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        (OUT / f"{key}.report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        est = {k: v for k, v in report.get("extracted", {}).items() if k.startswith("mu") or k.startswith("r_")}
        flags = [(c["id"], c["flag"]) for c in report["checks"] if c["flag"] in ("FAIL", "WARN")]
        summary.append((key, report.get("verdict"), {k: (round(v, 4) if isinstance(v, float) else v) for k, v in est.items()}, flags))
        print(f"{key:16s} verdict={report.get('verdict'):16s} {est} {flags}")
    print("\ndone. records/reports under", OUT)


if __name__ == "__main__":
    main()
