"""Animate two mobility extractions from one measured Zhang et al. sweep.

Three clear steps with fixed panels:
1. Measure the transfer curve.
2. Use its slope to obtain the two-probe mobility.
3. Add VP1/VP2 and compare the gated four-probe result directly.

Rerun: python examples/make_zhang_measured_demo.py   (needs pillow)
Output: docs/figures/zhang_measured_transfer.{gif,png,svg,pdf}
"""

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
OUT = ROOT / "docs" / "figures"
BLUE, ORANGE, GREEN, INK, GRAY = (
    "#245982", "#C65D21", "#00785E", "#1b252d", "#65717a")
UNIT = r"cm$^2$ V$^{-1}$ s$^{-1}$"


def main():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    curve = record["curves"]["transfer_4pp"]
    vg, ids, vp1, vp2 = (np.asarray(curve[key]) for key in
                         ("vg_V", "ids_A", "vp1_V", "vp2_V"))
    device = record["device"]
    geometry = device["geometry"]
    bias = record["measurement"]["bias"]["drain_V"]
    _, apparent = mobility.derivative_linear(
        vg, ids, bias, geometry["channel_length_cm"],
        geometry["channel_width_cm"], device["gate_capacitance_F_cm2"])
    result = assess_record(record)["extracted"]
    valid = np.asarray(result["valid_mask_4pp"], dtype=bool)
    corrected = np.where(valid,
                         np.asarray(result["mu_4pp_hofstein"], dtype=float),
                         np.nan)
    anchor = int(np.flatnonzero(vg == -30)[0])
    assert 0 < anchor < len(vg) - 1 and valid[anchor]
    x = vg[anchor]
    current = np.abs(ids) * 1e6
    slope = np.gradient(current, vg)[anchor]
    tangent_x = np.array([x - 8, x + 12])

    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 10,
        "axes.labelsize": 10,
        "axes.titlesize": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "legend.fontsize": 8.5,
        "legend.frameon": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
    })
    width_in = 9.0
    fig = plt.figure(figsize=(width_in, 4.8), dpi=1000 / width_in)
    grid = fig.add_gridspec(2, 2, left=0.085, right=0.965, bottom=0.16,
                            top=0.65, wspace=0.32, hspace=0.82)
    transfer = fig.add_subplot(grid[0, 0])
    probes = fig.add_subplot(grid[1, 0], sharex=transfer)
    output = fig.add_subplot(grid[:, 1])
    fig.text(0.085, 0.96, "From one measured sweep to two mobility values",
             weight="bold", fontsize=16, color=INK, va="top")
    fig.text(0.085, 0.90,
             "Zhang et al. measured data  |  295 K  |  $V_{DS}=-3$ V  |  "
             "Cambridge Apollo, CC BY 4.0", color=GRAY, fontsize=9.5,
             va="top")
    step_texts = [fig.text(x, 0.82, label, ha="center", fontsize=10,
                           color="#b5bec4")
                  for x, label in zip((0.24, 0.50, 0.77),
                                      ("1  Measure $I_D$", "2  Slope → 2P",
                                       "3  Add probes → 4PP"))]
    stage = fig.text(0.5, 0.745, "", weight="bold", fontsize=12.5,
                     ha="center")
    note = fig.text(0.5, 0.045, "", fontsize=10.5, ha="center", color=INK)

    transfer.set_title("a  Measured transfer curve", loc="left",
                       weight="bold")
    transfer.set(ylabel=r"$|I_D|$ (µA)", xlabel=r"$V_G$ (V)",
                 xlim=(-45, 105))
    probes.set_title("b  Internal probe voltages", loc="left", weight="bold")
    probes.set(ylabel="probe voltage (V)", xlabel=r"$V_G$ (V)",
               ylim=(-3.15, 0.17))
    output.set_title("c  Mobility from the same measurement", loc="left",
                     weight="bold")
    output.set(ylabel=rf"$\mu$ ({UNIT})", xlabel=r"$V_G$ (V)",
               ylim=(0, 5.5), xlim=(-45, 70))
    for ax in (transfer, probes, output):
        ax.grid(axis="y", color="#e7ecef", lw=0.7)
        ax.set_axisbelow(True)

    transfer.plot(vg, current, color=BLUE, lw=1.9,
                  label="measured $|I_D|$")
    transfer.legend(loc="lower left")
    tangent, = transfer.plot(tangent_x,
                             current[anchor] + slope * (tangent_x - x),
                             "--", color=ORANGE, lw=1.8,
                             label="local slope at $-30$ V")
    current_dot, = transfer.plot(x, current[anchor], "o", color=ORANGE,
                                 ms=5.5, mec="white", mew=0.7)
    p1, = probes.plot(vg, vp1, color=GREEN, lw=1.8, label=r"$V_{P1}$")
    p2, = probes.plot(vg, vp2, color=GREEN, lw=1.8, ls="--",
                      label=r"$V_{P2}$")
    two, = output.plot(vg, apparent, color=ORANGE, lw=1.9,
                       label="2P from transfer slope")
    four, = output.plot(vg, corrected, color=GREEN, lw=2.0,
                        label="4PP Hofstein (Eq. 8)")
    two_dot, = output.plot(x, apparent[anchor], "o", color=ORANGE, ms=5.5,
                           mec="white", mew=0.7)
    four_dot, = output.plot(x, corrected[anchor], "s", color=GREEN, ms=5.5,
                            mec="white", mew=0.7)
    guides = [ax.axvline(x, color="#9aa6ad", lw=0.9, ls=":")
              for ax in (transfer, probes, output)]
    probe_placeholder = probes.text(
        0.5, 0.52, "$V_{P1}$ and $V_{P2}$\nare added in step 3",
        transform=probes.transAxes, ha="center", va="center", color=GRAY)
    output_placeholder = output.text(
        0.5, 0.52, "The 2P mobility\nappears in step 2",
        transform=output.transAxes, ha="center", va="center", color=GRAY)
    value_box = output.text(
        0.05, 0.07, "", transform=output.transAxes, ha="left", va="bottom",
        fontsize=10, bbox=dict(boxstyle="round,pad=0.4", fc="white",
                               ec="#ccd5da", lw=0.8))
    output.text(0.34, 0.96, "display limited to $V_G\\leq70$ V",
                transform=output.transAxes, ha="left", va="top",
                fontsize=8, color=GRAY)

    titles = (
        "Measure the drain current while sweeping the gate",
        "The local slope gives the two-probe mobility",
        "Add $V_{P1}$ and $V_{P2}$ to obtain the four-probe mobility",
    )
    notes = (
        "One measured sweep; the drain bias is fixed. No mobility has been calculated yet.",
        rf"At $-30$ V: the tangent gives $|g_m|={abs(slope)*1000:.1f}$ nA/V and "
        rf"$\mu_{{2P}}={apparent[anchor]:.2f}$ {UNIT}.",
        "Same device and same current: the green 4PP curve also uses the two measured probe voltages.",
    )
    colors = (BLUE, ORANGE, GREEN)
    frames = []
    for idx in range(3):
        stage.set_text(titles[idx])
        stage.set_color(colors[idx])
        note.set_text(notes[idx])
        for text_i, text in enumerate(step_texts):
            text.set_color(colors[idx] if text_i == idx else "#b5bec4")
            text.set_weight("bold" if text_i == idx else "normal")
        for artist in (guides[0], guides[2], tangent, current_dot, two,
                       two_dot):
            artist.set_visible(idx >= 1)
        for artist in (guides[1], p1, p2, four, four_dot):
            artist.set_visible(idx == 2)
        probe_placeholder.set_visible(idx < 2)
        output_placeholder.set_visible(idx == 0)
        if idx == 0:
            value_box.set_text("")
        elif idx == 1:
            value_box.set_text(rf"at $-30$ V:  2P = {apparent[anchor]:.2f}"
                               "\n" + UNIT)
            output.legend(handles=[two], loc="upper right")
            transfer.legend(loc="lower left")
        else:
            value_box.set_text(rf"at $-30$ V:  2P = {apparent[anchor]:.2f}   |   "
                               rf"4PP = {corrected[anchor]:.2f}"
                               "\n" + UNIT)
            output.legend(handles=[two, four], loc="upper right")
            probes.legend(loc="center left")
        fig.canvas.draw()
        frames.append(Image.fromarray(
            np.asarray(fig.canvas.buffer_rgba()).copy()).convert("RGB"))

    stem = OUT / "zhang_measured_transfer"
    frames[0].save(stem.with_suffix(".gif"), save_all=True,
                   append_images=frames[1:], duration=[3200, 4300, 6500],
                   loop=0)
    fig.savefig(stem.with_suffix(".png"), dpi=600)
    fig.savefig(stem.with_suffix(".svg"))
    fig.savefig(stem.with_suffix(".pdf"))
    plt.close(fig)
    print(f"At VG = -30 V: 2P = {apparent[anchor]:.2f}, "
          f"4PP = {corrected[anchor]:.2f} cm^2/(V s).")
    print(f"4PP plotted at {valid.sum()}/{len(vg)} points using the benchmark validity mask.")


if __name__ == "__main__":
    main()
