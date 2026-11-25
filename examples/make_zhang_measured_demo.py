"""Animate two mobility extractions from one measured Zhang et al. sweep."""

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fetcheck import assess_record, mobility  # noqa: E402

RECORD = ROOT / "benchmarks/zhang2025/results/4PP_new_295k--Transfer_-3V__branch0.record.json"
OUT = ROOT / "docs/figures"
BLUE, ORANGE, GREEN = "#245982", "#b44623", "#00785e"


def main():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    curve = record["curves"]["transfer_4pp"]
    vg, ids, vp1, vp2 = (np.asarray(curve[key]) for key in
                         ("vg_V", "ids_A", "vp1_V", "vp2_V"))
    device = record["device"]
    geometry = device["geometry"]
    bias = record["measurement"]["bias"]["drain_V"]
    _, apparent = mobility.derivative_linear(
        vg, ids, bias, geometry["channel_length_cm"], geometry["channel_width_cm"],
        device["gate_capacitance_F_cm2"],
    )
    result = assess_record(record)["extracted"]
    valid = np.asarray(result["valid_mask_4pp"], dtype=bool)
    corrected = np.where(valid, np.asarray(result["mu_4pp_hofstein"], dtype=float), np.nan)
    anchor = int(np.flatnonzero(vg == -30)[0])
    assert 0 < anchor < len(vg) - 1 and valid[anchor]
    x = vg[anchor]
    current = np.abs(ids) * 1e6
    slope = np.gradient(current, vg)[anchor]
    tangent_x = np.array([x - 8, x + 12])

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
        "svg.fonttype": "none", "pdf.fonttype": 42,
    })
    gif_width_px = 940
    width_in = 8.4
    fig = plt.figure(figsize=(width_in, 4.7), dpi=gif_width_px / width_in)
    grid = fig.add_gridspec(2, 2, left=.11, right=.96, bottom=.16, top=.75,
                           wspace=.36, hspace=.78)
    transfer = fig.add_subplot(grid[0, 0])
    probes = fig.add_subplot(grid[1, 0], sharex=transfer)
    output = fig.add_subplot(grid[:, 1], sharex=transfer)
    fig.text(.11, .954, "Zhang et al. measured transfer sweep", weight="bold", fontsize=14)
    fig.text(.11, .908, "295 K  |  VDS = −3 V  |  100 → −40 V  |  Cambridge Apollo, CC BY 4.0",
             color=".32")
    stage = fig.text(.11, .846, "", weight="bold", fontsize=10)
    note = fig.text(.11, .035, "", fontsize=8.5)
    transfer.plot(vg, current, color=BLUE, lw=1.5)
    transfer.set(title="a   Measured transfer curve", ylabel=r"$|I_D|$ (µA)",
                 xlabel=r"$V_G$ (V)")
    probes.set(title="b   Internal probe voltages", ylabel="Probe voltage (V)",
               xlabel=r"$V_G$ (V)", ylim=(-3.15, .17))
    unit = r"cm$^2$ V$^{-1}$ s$^{-1}$"
    output.set(title="c   Extracted mobility", ylabel=fr"$\mu$ ({unit})",
               xlabel=r"$V_G$ (V)", ylim=(0, 1.14 * np.nanmax([apparent, corrected])))
    output.set_xlim(-45, 105)
    for ax in (transfer, probes, output):
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)

    guides = [ax.axvline(x, color=".63", lw=.85, ls=":") for ax in (transfer, probes, output)]
    tangent, = transfer.plot(tangent_x, current[anchor] + slope * (tangent_x - x),
                             "--", color=ORANGE, lw=1.5)
    current_dot, = transfer.plot(x, current[anchor], "o", color=ORANGE, ms=4)
    p1, = probes.plot(vg, vp1, color=GREEN, lw=1.5, label=r"$V_{P1}$")
    p2, = probes.plot(vg, vp2, color=GREEN, lw=1.5, ls="--", label=r"$V_{P2}$")
    probe_legend = probes.legend(loc="center left", frameon=False)
    two, = output.plot(vg, apparent, color=ORANGE, lw=1.45, label="2P slope (Eq. 1)")
    four, = output.plot(vg, corrected, color=GREEN, lw=1.55, label="4PP Hofstein (Eq. 8)")
    two_dot, = output.plot(x, apparent[anchor], "o", color=ORANGE, ms=4)
    four_dot, = output.plot(x, corrected[anchor], "s", color=GREEN, ms=4)
    titles = ("1   Sweep the gate and measure the drain current",
              "2   Convert the transfer-curve slope to apparent mobility",
              "3   Add the internal probe voltages and apply Hofstein")
    notes = (
        "One measured sweep from the four-probe device. Drain bias is held fixed.",
        "At −30 V, the dashed tangent gives the local slope used in Eq. 1 with the terminal drain bias.",
        f"At −30 V: 2P = {apparent[anchor]:.2f}   |   4PP = {corrected[anchor]:.2f} {unit}. "
        "4PP uses the same current and both probe voltages.",
    )
    frames = []
    for idx in range(3):
        stage.set_text(titles[idx])
        stage.set_color((BLUE, ORANGE, GREEN)[idx])
        note.set_text(notes[idx])
        for artist in (guides[0], guides[2], tangent, current_dot, two, two_dot):
            artist.set_visible(idx >= 1)
        for artist in (guides[1], p1, p2, probe_legend, four, four_dot):
            artist.set_visible(idx == 2)
        probes.set_visible(idx == 2)
        output.set_visible(idx >= 1)
        if idx == 1:
            output.legend(handles=[two], loc="upper left", frameon=False)
        elif idx == 2:
            output.legend(handles=[two, four], loc="upper left", frameon=False)
        fig.canvas.draw()
        frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba()).copy()).convert("RGB"))

    stem = OUT / "zhang_measured_transfer"
    frames[0].save(stem.with_suffix(".gif"), save_all=True, append_images=frames[1:],
                   duration=[2700, 3900, 5500], loop=0)
    fig.savefig(stem.with_suffix(".png"), dpi=600)
    fig.savefig(stem.with_suffix(".svg"))
    fig.savefig(stem.with_suffix(".pdf"))
    plt.close(fig)
    print(f"At VG = -30 V: 2P = {apparent[anchor]:.2f}, "
          f"4PP = {corrected[anchor]:.2f} cm^2/(V s).")
    print(f"4PP plotted at {valid.sum()}/{len(vg)} points using the benchmark validity mask.")


if __name__ == "__main__":
    main()
