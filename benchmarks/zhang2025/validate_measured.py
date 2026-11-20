"""Reproducible measured-data benchmark from Zhang et al. 2025 (CC BY 4.0).

Run from the repository root: python benchmarks/zhang2025/validate_measured.py
The downloaded archive is immutable by checksum. No ZIP paths are extracted.
Reports are first-party model applications, not independent proof of the model.
"""
from pathlib import Path
import csv
import hashlib
import io
import json
import re
import sys
import os
import urllib.request
import zipfile

import numpy as np

if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from fetcheck import assess_record

HERE = Path(__file__).resolve().parent
URL = "https://api.repository.cam.ac.uk/server/api/core/bitstreams/c82419e5-44f3-4d9a-aa80-c1cd85eec0cd/content"
DOI = "10.17863/CAM.120081"
ARCHIVE = HERE / "raw" / "4PP_FET_Room_Temperature_Fig2.zip"
EXPECTED_SHA256 = "8922b704e5b4a9238565dd96c83a50794869ed9840c1bce86c28659240d0bf17"

def branches(vg):
    """Maximal strictly monotonic segments; explicit turning point shared."""
    start, direction = 0, 0
    for i in range(1, len(vg)):
        step = np.sign(vg[i] - vg[i-1])
        if step == 0:
            if i-start >= 3:
                yield start, i
            start, direction = i, 0
        elif direction and step != direction:
            if i-start >= 3:
                yield start, i
            start, direction = i-1, step
        else:
            direction = step
    if len(vg)-start >= 3:
        yield start, len(vg)

def main():
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    if not ARCHIVE.exists():
        with urllib.request.urlopen(URL, timeout=30) as response:
            payload = response.read()
        ARCHIVE.write_bytes(payload)
    payload = ARCHIVE.read_bytes()
    checksum = hashlib.sha256(payload).hexdigest()
    if checksum != EXPECTED_SHA256:
        raise ValueError("source checksum differs from the reviewed archive")
    manifest_path = HERE / "source_manifest.json"
    if manifest_path.exists():
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        if old["archive_sha256"] != checksum:
            raise ValueError("source archive changed; review before replacing baseline")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    results = []
    source_files = []
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for member in sorted(archive.namelist()):
            if "--Transfer_" not in member or not member.lower().endswith(".csv"):
                continue
            raw = archive.read(member)
            lines = raw.decode("utf-8-sig").splitlines()
            attributes = json.loads(lines[0].split("ATTRIBUTES:",1)[1])
            headers = re.findall(r'"([^"]+)"', lines[1])
            data = np.asarray([[float(v) for v in row] for row in
                               csv.reader(lines[2:],skipinitialspace=True) if row], dtype=float)
            columns = ["Set SG Voltage [V]", "SD Current [A]", "Four Point Probe 1 [V]", "Four Point Probe 2 [V]"]
            selected = data[:, [headers.index(c) for c in columns]]
            vds = float(np.median(data[:, headers.index("Set SD Voltage [V]")]))
            source_files.append({"member":member,"sha256":hashlib.sha256(raw).hexdigest(),
                                 "attributes":attributes,"columns":columns,"rows":len(data)})
            # Split original scan order before any filtering. Preserve every exclusion.
            for branch,(lo,hi) in enumerate(branches(selected[:,0])):
                arr=selected[lo:hi]
                finite=np.all(np.isfinite(arr),axis=1)
                rows=np.arange(lo,hi)[finite]
                arr=arr[finite]
                if len(arr)<3:
                    continue
                record_id=Path(member).stem.replace(" ","_")+"__branch"+str(branch)
                record={"schema_version":"0.2.0","record_id":record_id,
                        "source":{"doi":DOI,"article_doi":"10.1002/aelm.202400924",
                                  "type":"raw_measurement","archive_sha256":checksum,
                                  "member":member,"member_sha256":hashlib.sha256(raw).hexdigest(),
                                  "original_data_rows_zero_based":rows.tolist(),
                                  "excluded_nonfinite_rows_zero_based":np.arange(lo,hi)[~finite].tolist(),
                                  "license":"CC-BY-4.0",
                                  "geometry_override":"D4P=570 um from article SI S1, not 600 um metadata default"},
                        "device":{"geometry":{"channel_length_cm":.06,"channel_width_cm":.012},
                                  "gate_capacitance_F_cm2":11.5e-9,"probe_distance_cm":.057},
                        "measurement":{"technique":"fet_4pp","bias":{"drain_V":vds},
                                       "regime":"linear","temperature_K":295,
                                       "scan_rate_V_s":None,"hysteresis_direction":None},
                        "curves":{"transfer_4pp":{"vg_V":arr[:,0].tolist(),"ids_A":arr[:,1].tolist(),
                                                 "vp1_V":arr[:,2].tolist(),"vp2_V":arr[:,3].tolist()}},
                        "analysis_options":{"gca_valid":True,"carrier_type":"hole","threshold_V":94.,
                                            "pinchoff_field_V_mm":20.,
                                            "model_evidence":"Reference continuous-gate room-temperature study; threshold from article."}}
                report=assess_record(record)
                (out/(record_id+".record.json")).write_text(json.dumps(record,indent=2,allow_nan=False),encoding="utf-8")
                (out/(record_id+".report.json")).write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
                # Fixed VG=-40 V is the article's comparison condition.
                curve=report["extracted"].get("mu_4pp_hofstein")
                valid=report["extracted"].get("valid_mask_4pp")
                at_40=None
                if curve is not None:
                    matches=np.flatnonzero(np.isclose(arr[:,0],-40))
                    if matches.size and valid[int(matches[0])]:
                        at_40=curve[int(matches[0])]
                results.append({"record_id":record_id,"drain_V":vds,"branch":branch,
                                "points":len(arr),"verdict":report["verdict"],
                                "mu_VG_minus40_cm2_Vs":at_40,
                                "median_mu_cm2_Vs":report["extracted"].get("mu_4pp_hofstein_median"),
                                "recommended":report["corrected"] is not None})
    manifest={"dataset_doi":DOI,"article_doi":"10.1002/aelm.202400924","download_url":URL,
              "license":"CC-BY-4.0","attribution":"Youcheng Zhang et al., Cambridge Apollo dataset",
              "archive_sha256":checksum,"members":source_files,
              "transforms":["split strictly monotonic branches in acquisition order",
                            "exclude and log non-finite values only in selected measurement columns",
                            "override metadata D4P=600 um with article SI D4P=570 um",
                            "use continuous-gate threshold=94 V and Ci=11.5 nF/cm2",
                            "record static-validity mask; no inferred probe-saturation evidence"]}
    manifest_path.write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding="utf-8")
    (out/"summary.json").write_text(json.dumps(results,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"archive_sha256":checksum,"records":len(results),
                      "VG_minus40_VDS_minus3":[r for r in results if r["drain_V"] == -3]},indent=2))
    # Broad published-condition check, not an assertion that all gates equal 3.4.
    low=[r["mu_VG_minus40_cm2_Vs"] for r in results if abs(r["drain_V"])<=6 and r["mu_VG_minus40_cm2_Vs"] is not None]
    if not low or not all(2 < v < 5 for v in low):
        raise AssertionError("measured low-field anchor outside broad reference regime; inspect source and transforms")
    compared = [r["mu_VG_minus40_cm2_Vs"] for r in results
                if abs(r["drain_V"]) in (1.2, 3.0, 6.0)]
    if len(compared) != 6 or not all(v is not None and 3.2 <= v <= 3.6 for v in compared):
        raise AssertionError("published-condition subset outside 3.4 +/- 0.2 cm2/Vs")
    print("MEASURED LOW-FIELD REGIME CHECK PASSED")

if __name__=="__main__":
    main()
