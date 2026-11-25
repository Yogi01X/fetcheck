"""Draw a simple three-step mobility-extraction workflow.

Only the essential information is retained:
(a) the transfer curve and its local slope;
(b) the resulting two-probe mobility with Eq. 1;
(c) the four-probe mobility after adding VP1/VP2 and applying Eq. 8.
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fetcheck import mobility, synth  # noqa: E402

CURRENT, TWO, FOUR, INK, GRAY = "#245879", "#a84020", "#007560", "#1b252d", "#65717a"
VDS, VTH, ANCHOR = -3.0, 94.0, 40.0
UNIT = r"cm$^2$ V$^{-1}$ s$^{-1}$"


def hall_bar(vg):
    """Return signed simulated current and the two internal probe potentials."""
    ov = np.maximum(VTH - vg, 0)
    rc = synth.rc_w_true(ov) / synth.W4
    source = synth.SRC_FRAC * rc
    current = synth.gca_j(ov, abs(VDS), synth.L4, synth.W4,
                          source, rc - source)
    near = synth.chan_v(ov, current, synth.PROBE_EDGE, synth.L4,
                        synth.W4, source)
    far = synth.chan_v(ov, current, synth.L4 - synth.PROBE_EDGE,
                       synth.L4, synth.W4, source)
    return -current, -(current * source + far), -(current * source + near)


def main():
    vg = np.arange(-40.0, 102.0, 2.0)
    ids, vp1, vp2 = hall_bar(vg)
    current = np.abs(ids) * 1e6
    _, two = mobility.derivative_linear(vg, ids, VDS, synth.L4, synth.W4,
                                        synth.CI)
    _, four = mobility.hofstein_4pp(vg, ids, vp1, vp2, VTH,
                                    synth.D4P, synth.W4, synth.CI)
    truth = synth.mu_true(np.maximum(VTH - vg, 0))
    valid = np.isfinite(four) & (vg <= 80)
    np.testing.assert_allclose(four[valid], truth[valid], rtol=1e-9)
    i = np.flatnonzero(vg == ANCHOR).item()
    slope = np.gradient(current, vg)[i]
    tx = ANCHOR + np.array([-16, 16])

    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 9, "axes.labelsize": 9, "axes.linewidth": .8,
        "axes.spines.top": True, "axes.spines.right": True,
        "xtick.major.size": 3, "ytick.major.size": 3, "text.color": INK,
        "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
        "svg.fonttype": "none", "pdf.fonttype": 42, "legend.fontsize": 8,
        "legend.frameon": False,
    })
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(10.2, 4.2))
    fig.subplots_adjust(left=.07, right=.985, top=.68, bottom=.17,
                        wspace=.32)
    fig.text(.07, .965, "Mobility extraction from a FET transfer curve",
             fontsize=16, fontweight="bold")
    fig.text(.07, .905, r"Synthetic Hall bar  |  $V_{DS}=-3$ V  |  "
             r"$L=600$ µm, $W=120$ µm, $D_{4P}=570$ µm", color=GRAY)
    fig.add_artist(plt.Line2D([.07, .985], [.87, .87], color=INK, lw=.65,
                              transform=fig.transFigure))
    stages = ((a, "1  Measure and take the slope"),
              (b, "2  Apply Eq. 1: two-probe"),
              (c, "3  Add $V_{P1},V_{P2}$: four-probe"))
    for ax, label in stages:
        position = ax.get_position()
        fig.text((position.x0 + position.x1) / 2, .80, label,
                 ha="center", fontsize=11, weight="bold", color=INK)
    for left_ax, right_ax in ((a, b), (b, c)):
        left, right = left_ax.get_position(), right_ax.get_position()
        fig.add_artist(FancyArrowPatch(
            (left.x1 + .010, .80), (right.x0 - .010, .80),
            transform=fig.transFigure, arrowstyle="-|>", mutation_scale=13,
            color=GRAY, lw=1.0))

    for ax, letter, title in zip((a, b, c), "abc",
                                 ("Transfer curve and local slope",
                                  "Two-probe mobility",
                                  "Four-probe mobility")):
        ax.text(-.15, 1.10, letter, transform=ax.transAxes,
                fontweight="bold", fontsize=11)
        ax.set_title(title, loc="left", pad=8, fontweight="bold", fontsize=10)
        ax.set(xlim=(-40, 100), xlabel=r"$V_G$ (V)")
        ax.set_xticks([-40, 0, 40, 80, 100])
        ax.axvline(ANCHOR, ls=":", color=GRAY, lw=.8)

    # (a) The only experimental input needed for the 2P derivative.
    a.plot(vg, current, color=CURRENT, lw=1.8, label="terminal current")
    a.plot(tx, current[i] + slope * (tx - ANCHOR), "--", color=TWO, lw=1.5,
           label="local slope $g_m$")
    a.plot(ANCHOR, current[i], "o", ms=4.5, color=TWO, mec="white", mew=.55)
    a.set(ylim=(0, 3.4), ylabel=r"$|I_D|$ (µA)")
    a.legend(loc="lower left")
    a.text(.96, .92, rf"$|g_m|={abs(slope)*1000:.1f}$ nA/V at $+40$ V",
           transform=a.transAxes, ha="right", va="top", color=TWO, fontsize=8.5,
           bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})

    # (b) Eq. 1 and the mobility obtained by differentiating the same current.
    model = np.where(vg < VTH, truth, np.nan)
    b.plot(vg, model, color=INK, lw=1.1, ls="--", label="model input")
    b.plot(vg, two, color=TWO, lw=1.8, label="2P derivative")
    b.plot(ANCHOR, two[i], "o", ms=4.5, color=TWO, mec="white", mew=.55)
    b.set(ylim=(0, 6), ylabel=rf"$\mu$ ({UNIT})", yticks=[0, 2, 4, 6])
    b.legend(loc="upper left")
    b.text(.05, .07,
           r"$\mu_{2P}=\frac{L}{W}\frac{|dI_D/dV_G|}{C_i\,|V_{DS}|}$"
           "\n" + rf"at $+40$ V:  $\mu_{{2P}}={two[i]:.2f}$"
           "\n" + UNIT,
           transform=b.transAxes, color=TWO, fontsize=8.5, va="bottom",
           bbox={"facecolor": "white", "edgecolor": "#d5dbe0", "pad": 3})

    # (c) Adding probe voltages removes the contact-drop contribution.
    c.axvspan(80, 100, color="#eef1f3", zorder=0)
    c.plot(vg, model, color=INK, lw=1.1, ls="--", label="model input")
    c.plot(vg[valid], four[valid], "o", mfc="white", mec=FOUR, mew=.95,
           ms=3.4, markevery=3, label="4PP Hofstein (Eq. 8)")
    c.plot(ANCHOR, four[i], "o", ms=4.8, color=FOUR, mec="white", mew=.55)
    c.set(ylim=(0, 6), ylabel=rf"$\mu$ ({UNIT})", yticks=[0, 2, 4, 6])
    c.legend(loc="upper left")
    c.text(.05, .08,
           rf"$\mu_{{4PP}}={four[i]:.2f}$ {UNIT} at $+40$ V",
           transform=c.transAxes, color=FOUR, fontsize=8.5, va="bottom",
           bbox={"facecolor": "white", "edgecolor": "#d5dbe0", "pad": 3})
    fig.text(.07, .045,
             r"The same current is used in (b) and (c). Shading marks $V_G>+80$ V, "
             "where the 4PP result is omitted.", color=GRAY, fontsize=8)

    out = ROOT / "docs/figures/mobility_extraction_workflow"
    fig.savefig(out.with_suffix(".png"), dpi=600)
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)
    print(f"At +40 V: |gm| = {abs(slope)*1000:.2f} nA/V, "
          f"2P = {two[i]:.2f}, 4PP = {four[i]:.2f} cm^2/(V s)")


if __name__ == "__main__":
    main()
