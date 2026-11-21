"""Contact-resistance series analysis on the IIT-Flexterra dataset
(Zhang et al. 2025 Eqs. 9-10 applied to an independent source).

Run from the repository root: python examples/iit_flexterra_contact_series.py

p-type output curves at VG = -30 V for L = 8, 10, 15, 20, 30 um (W = 100 um).
The on-resistance is read from the |VD| <= 1 V segment (deep-linear: the
overdrive is ~33 V, so |VD|/overdrive < 3%), then R_on vs L is fitted;
the slope gives the intrinsic mobility and the intercept the contact
resistance. Caveats are recorded in the output JSON: single VG point,
threshold carried over from the L = 5 um device, and device-to-device
variation across the length series.
"""
from pathlib import Path
import hashlib
import json
import re
import sys
import urllib.request
import zipfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from import_iit_flexterra import fetch_archive, parse_sweep, drain_passes  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "literature_trial" / "iit_flexterra2021"
CI_F_CM2 = 8.8541878128e-14 * 3.01 / 7e-5
W_CM = 0.01
VTH = 3.52          # ELR estimate from the L=5 um deep-linear transfer (ptype_lin)
VG = -30.0
OV = VTH - VG       # hole overdrive
LENGTHS = [8, 10, 15, 20, 30]
MEMBER = "2021_transistor_sweeps/ptype_various_lengths/ptypeW100L{}_{}.dat"


def on_resistance(vd, ids, vmax=1.0):
    m = np.abs(vd) <= vmax
    slope, intercept = np.polyfit(vd[m], ids[m], 1)
    if abs(intercept) > 0.05 * max(abs(np.min(ids[m])), abs(np.max(ids[m])), 1e-12):
        print("  warning: non-negligible intercept", intercept)
    return 1.0 / slope, (slope, intercept)


def main():
    archive = fetch_archive()
    with zipfile.ZipFile(archive) as zf:
        texts = {n: zf.read(n).decode("utf-8", errors="replace") for n in zf.namelist()
                 if n.endswith(".dat")}
    rows = []
    for L in LENGTHS:
        member = MEMBER.format(L, f"VGS{int(VG)}")
        raster, data, gate_const = parse_sweep(texts[member])
        vd, ids = drain_passes(raster, data)[0]
        r_on, fit = on_resistance(vd, ids)
        rows.append((L, r_on, fit))
        print(f"L={L:3d} um  R_on = {r_on*1e-6:.3f} Mohm  slope fit {fit}")
    Ls = np.asarray([r[0] for r in rows], dtype=float) * 1e-4      # cm
    Rs = np.asarray([r[1] for r in rows], dtype=float)             # Ohm
    slope, rc = np.polyfit(Ls, Rs, 1)
    mu = 1.0 / (slope * W_CM * CI_F_CM2 * OV)                      # cm2/Vs
    rc_w = rc * W_CM
    summary = {
        "method": "Zhang 2025 Eqs. 9-10: R_on = L/(W*Ci*mu*ov) + R_C, deep-linear |VD|<=1 V",
        "threshold_V": VTH, "gate_V": VG, "overdrive_V": OV,
        "per_device_R_on_ohm": {str(int(L)): float(r) for L, r, _ in rows},
        "fit_slope_ohm_cm": float(slope), "contact_resistance_ohm": float(rc),
        "contact_resistance_ohm_cm": float(rc_w),
        "intrinsic_mobility_cm2_Vs": float(mu),
        "caveats": ["single VG=-30 V point", "threshold from the L=5 um device assumed for all lengths",
                    "device-to-device variation across the series", "only |VD|<=1 V used (deep-linear)"],
    }
    (OUT / "contact_series.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nintrinsic mobility from length series : {mu:.3f} cm2/Vs")
    print(f"contact resistance                   : {rc:.3g} Ohm  ({rc_w:.3g} Ohm cm)")
    print("saved to", OUT / "contact_series.json")


if __name__ == "__main__":
    main()
