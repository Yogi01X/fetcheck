"""QA figures for the IIT-Flexterra trial: transfers with validity windows,
hysteresis overlay, output characteristics, and the contact-resistance series.

Run from the repository root: python examples/make_iit_flexterra_qa.py
"""
from pathlib import Path
import json
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from import_iit_flexterra import fetch_archive, parse_sweep, gate_passes, drain_passes  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "literature_trial" / "iit_flexterra2021"
FIGS = OUT / "figs"
RED, BLUE, GREEN = "#E64B35", "#3C5488", "#00A087"

plt.rcParams.update({"font.family": "Arial", "font.size": 8, "axes.linewidth": 0.8,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 200, "savefig.dpi": 400, "savefig.bbox": "tight"})


def load():
    archive = fetch_archive()
    import zipfile
    with zipfile.ZipFile(archive) as zf:
        return {n: zf.read(n).decode("utf-8", errors="replace") for n in zf.namelist()
                if n.endswith(".dat")}


def transfers(carrier):
    if carrier == "hole":
        files = ["2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-0.1.dat",
                 "2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-5.dat",
                 "2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VDS-30.dat"]
        drains = [-0.1, -5.0, -30.0]
        vth = 3.52
    else:
        files = ["2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS0p1.dat",
                 "2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS1.dat",
                 "2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VDS30.dat"]
        drains = [0.1, 1.0, 30.0]
        vth = 3.29
    return files, drains, vth


def main():
    FIGS.mkdir(parents=True, exist_ok=True)
    members = load()

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.1))
    for ax, carrier, color in zip(axes, ("hole", "electron"), (RED, BLUE)):
        files, drains, vth = transfers(carrier)
        for member, vds in zip(files, drains):
            raster, data, _ = parse_sweep(members[member])
            for p in range(len(data) // raster[2]):
                vg, ids = gate_passes(raster, data)[p]
                ax.plot(vg, np.abs(ids), color=color, lw=0.9 if p == 0 else 0.5,
                        ls="-" if p == 0 else "--", alpha=0.9 if p == 0 else 0.45)
        ax.axvline(vth, color="k", lw=0.7, ls=":")
        ov = (vth - (-30)) if carrier == "hole" else (30 - vth)
        lo = -30 if carrier == "hole" else vth + 2
        hi = vth - 2 if carrier == "hole" else 30
        ax.axvspan(lo, hi, color=color, alpha=0.06)
        ax.text(0.03, 0.95, "deep-linear\nwindow" if carrier == "hole" else "",
                transform=ax.transAxes, va="top", fontsize=6.5, color=color)
        ax.set_title("(a) p-type, lights off" if carrier == "hole" else "(b) n-type, lights on")
        ax.set_xlabel(r"$V_G$ (V)")
        ax.set_ylabel(r"$|I_{DS}|$ (A)")
        ax.set_yscale("log")
    fig.savefig(FIGS / "iit_transfers.png")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.1))
    outputs = [("2021_transistor_sweeps/ptype_W100L5_lights_off/ptypeW100L5_VGS-30.dat", RED, "p"),
               ("2021_transistor_sweeps/ntype_W100L5_lights_on/ntypeW100L5_VGS30.dat", BLUE, "n")]
    for ax, (member, color, tag) in zip(axes, outputs):
        raster, data, gate_const = parse_sweep(members[member])
        vd, ids = drain_passes(raster, data)[0]
        ax.plot(vd, np.abs(ids), color=color, lw=1.0)
        i20 = np.abs(ids[int(np.argmin(np.abs(vd - 20.0)))])
        i30 = np.abs(ids[int(np.argmin(np.abs(vd - 30.0)))])
        ax.annotate(r"$I_{30}/I_{20}$=%.2f" % (i30 / i20), xy=(30, i30),
                    xytext=(14, i30 * 0.9), fontsize=7, color=color,
                    arrowprops=dict(arrowstyle="-", lw=0.6, color=color))
        ax.set_title(f"({chr(99 if tag=='p' else 100)}) {tag}-type output, V_G = {gate_const:.0f} V")
        ax.set_xlabel(r"$V_D$ (V)")
        ax.set_ylabel(r"$|I_{DS}|$ (A)")
    fig.savefig(FIGS / "iit_outputs.png")
    plt.close(fig)

    series = json.loads((OUT / "contact_series.json").read_text(encoding="utf-8"))
    Ls = np.asarray(sorted(float(k) for k in series["per_device_R_on_ohm"]))
    Rs = np.asarray([series["per_device_R_on_ohm"][str(int(l))] for l in Ls]) * 1e-6
    slope, rc = np.polyfit(Ls * 1e-4, Rs * 1e6, 1)
    fig, ax = plt.subplots(figsize=(3.4, 2.9))
    ax.plot(Ls, Rs, "o", ms=4.5, color=GREEN, mfc="white", mew=1.2)
    ax.plot(Ls, (slope * Ls * 1e-4 + rc) * 1e-6, "-", color=GREEN, lw=0.9)
    ax.set_xlabel(r"channel length $L$ (µm)")
    ax.set_ylabel(r"$R_{on}$ (MΩ), $|V_D| \leq 1$ V")
    ax.set_title("(e) length series, p-type, V_G = −30 V")
    ax.text(0.05, 0.92, r"$\mu_{intr}$ = %.3f cm$^2$/Vs" % series["intrinsic_mobility_cm2_Vs"] +
            "\n" + r"$R_C W$ = %.2f kΩ·cm" % (series["contact_resistance_ohm_cm"] / 1e3),
            transform=ax.transAxes, va="top", fontsize=7)
    fig.savefig(FIGS / "iit_contact_series.png")
    plt.close(fig)
    print("QA figures written to", FIGS)


if __name__ == "__main__":
    main()
