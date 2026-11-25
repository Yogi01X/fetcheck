"""Draw the README extraction workflow using one Zhang-scale synthetic Hall bar."""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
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
    j = synth.gca_j(ov, abs(VDS), synth.L4, synth.W4, source, rc - source)
    near = synth.chan_v(ov, j, synth.PROBE_EDGE, synth.L4, synth.W4, source)
    far = synth.chan_v(ov, j, synth.L4 - synth.PROBE_EDGE, synth.L4, synth.W4, source)
    return -j, -(j * source + far), -(j * source + near)


def main():
    vg = np.arange(-40.0, 102.0, 2.0)
    ids, vp1, vp2 = hall_bar(vg)
    current = np.abs(ids) * 1e6
    _, two = mobility.derivative_linear(vg, ids, VDS, synth.L4, synth.W4, synth.CI)
    _, four = mobility.hofstein_4pp(
        vg, ids, vp1, vp2, VTH, synth.D4P, synth.W4, synth.CI)
    truth = synth.mu_true(np.maximum(VTH - vg, 0))
    valid = np.isfinite(four) & (vg <= 80)
    np.testing.assert_allclose(four[valid], truth[valid], rtol=1e-9)
    i = np.flatnonzero(vg == ANCHOR).item()
    slope = np.gradient(current, vg)[i]
    tx = ANCHOR + np.array([-16, 16])

    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"],
        "font.size": 8, "axes.labelsize": 8, "axes.linewidth": .7,
        "axes.spines.top": True, "axes.spines.right": True,
        "xtick.major.size": 3, "ytick.major.size": 3, "text.color": INK,
        "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
        "svg.fonttype": "none", "pdf.fonttype": 42, "legend.fontsize": 7,
        "legend.frameon": False,
    })
    fig, grid = plt.subplots(2, 3, figsize=(10.2, 6.8))
    fig.subplots_adjust(left=.07, right=.985, top=.77, bottom=.09,
                        wspace=.40, hspace=.68)
    fig.text(.07, .965, "Mobility extraction from a FET transfer curve",
             fontsize=15, fontweight="bold")
    fig.text(.07, .928, r"Synthetic Hall bar  |  $V_{DS}=-3$ V  |  "
             r"$L=600$ µm, $W=120$ µm, $D_{4P}=570$ µm", color=GRAY)
    fig.add_artist(plt.Line2D([.07, .985], [.905, .905], color=INK, lw=.65,
                              transform=fig.transFigure))
    # Each column is one stage of the workflow; arrows make the order explicit.
    a, b = grid[0, 0], grid[1, 0]
    c, d = grid[0, 1], grid[1, 1]
    e, f = grid[0, 2], grid[1, 2]
    stages = ((a, "1  Measure the transfer curve"),
              (c, "2  Extract two-probe mobility"),
              (e, "3  Add probes for four-probe mobility"))
    for ax, label in stages:
        position = ax.get_position()
        fig.text((position.x0 + position.x1) / 2, .855, label,
                 ha="center", fontsize=10.5, weight="bold", color=INK)
    for left_ax, right_ax in ((a, c), (c, e)):
        left, right = left_ax.get_position(), right_ax.get_position()
        fig.add_artist(FancyArrowPatch(
            (left.x1 + .012, .855), (right.x0 - .012, .855),
            transform=fig.transFigure, arrowstyle="-|>", mutation_scale=13,
            color=GRAY, lw=1.0))
    titles = ("Semilog transfer curve", "Local slope on linear axes",
              "Convert slope to mobility", "Apparent mobility across the sweep",
              "Internal probe voltages", "Four-probe mobility")
    for ax, letter, title in zip((a, b, c, d, e, f), "abcdef", titles):
        ax.text(-.16, 1.09, letter, transform=ax.transAxes,
                fontweight="bold", fontsize=11)
        ax.set_title(title, loc="left", pad=8, fontweight="bold", fontsize=9)
        if ax is not c:
            ax.set(xlim=(-40, 100), xlabel=r"$V_G$ (V)")
            ax.set_xticks([-40, 0, 40, 80, 100])

    positive = current > 0
    a.semilogy(vg[positive], current[positive], color=CURRENT, lw=1.7)
    a.set(ylim=(1e-3, 5), ylabel=r"$|I_D|$ (µA)")
    a.text(.05, .10, "Zero-current samples omitted", transform=a.transAxes,
           color=GRAY, fontsize=7)

    b.plot(vg, current, color=CURRENT, lw=1.7)
    b.plot(tx, current[i] + slope * (tx - ANCHOR), "--", color=TWO, lw=1.35)
    b.vlines(ANCHOR, 0, current[i], ls=":", color=GRAY, lw=.8)
    b.plot(ANCHOR, current[i], "o", ms=4, color=TWO, mec="white", mew=.55)
    b.set(ylim=(0, 3.4), ylabel=r"$|I_D|$ (µA)")
    b.text(.95, .87, r"$|g_m|$ at $V_G=+40$ V", transform=b.transAxes,
           ha="right", color=TWO, bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})

    c.set_axis_off()
    c.add_patch(FancyBboxPatch((0, .02), 1, .96, transform=c.transAxes,
                               boxstyle="round,pad=0.02,rounding_size=0.02",
                               facecolor="#f7f9fa", edgecolor="#d5dbe0",
                               lw=.8, zorder=-1))
    c.add_patch(Rectangle((0, .02), .045, .96, transform=c.transAxes,
                          facecolor=TWO, edgecolor="none"))
    c.text(.10, .86, "Eq. 1   two-probe apparent mobility", transform=c.transAxes,
           fontsize=8.5, weight="bold", color=INK)
    c.text(.10, .54, r"$\mu_{2P}=\frac{L}{W}\frac{|dI_D/dV_G|}{C_i\,|V_{DS}|}$",
           transform=c.transAxes, fontsize=15)
    c.text(.10, .30, rf"$|g_m|={abs(slope)*1000:.1f}$ nA/V  |  $C_i=11.5$ nF/cm$^2$",
           transform=c.transAxes, fontsize=8)
    c.text(.10, .17, rf"$\mu_{{2P}}={two[i]:.2f}$ {UNIT}",
           transform=c.transAxes, color=TWO, fontsize=10.0, fontweight="bold")
    c.text(.10, .06, "evaluated at $V_G=+40$ V", transform=c.transAxes,
           color=TWO, fontsize=8)

    for ax in (d, f):
        model = np.where(vg < VTH, truth, np.nan)
        ax.plot(vg, model, color=INK, lw=1, ls="--", label="Model input")
        ax.plot(vg, two, color=TWO, lw=1.55, label="2P derivative")
        ax.axvline(ANCHOR, ls=":", color=GRAY, lw=.8)
        ax.axvline(VTH, ls="--", color="#b9c2c8", lw=.7)
        ax.set(ylim=(0, 6), ylabel=rf"$\mu$ ({UNIT})")
        ax.set_yticks([0, 2, 4, 6])
    d.plot(ANCHOR, two[i], "o", ms=4, color=TWO, mec="white", mew=.55)
    d.legend(loc="upper left")

    conducting = np.abs(ids) > 0
    e.plot(vg[conducting], vp1[conducting] / VDS, color=FOUR, lw=1.55,
           label=r"$V_{P1}/V_{DS}$")
    e.plot(vg[conducting], vp2[conducting] / VDS, color=FOUR, lw=1.4, ls="--",
           label=r"$V_{P2}/V_{DS}$")
    e.set(ylim=(0, 1.05), ylabel="Normalized probe voltage")
    e.set_yticks([0, .5, 1])
    e.legend(loc="center left")

    f.axvspan(80, 100, color="#e8ecef", zorder=0)
    f.plot(vg[valid], four[valid], "o", mfc="white", mec=FOUR, mew=.85, ms=2.9,
           markevery=3, label="4PP Hofstein (Eq. 8)")
    f.plot(ANCHOR, four[i], "o", ms=4.3, color=FOUR)
    f.legend(loc="upper left", ncol=2, columnspacing=1, handletextpad=.4,
             frameon=True, facecolor="white", edgecolor="none", framealpha=.94)
    f.text(.05, .13, rf"$\mu_{{4PP}}={four[i]:.2f}$ {UNIT} at +40 V",
           transform=f.transAxes, color=FOUR, fontsize=7.5,
           bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5})
    fig.text(.07, .024, r"All traces are simulated. Shading marks $V_G>+80$ V, "
             "where the 4PP result is omitted.", color=GRAY, fontsize=7.5)

    out = ROOT / "docs/figures/mobility_extraction_workflow"
    fig.savefig(out.with_suffix(".png"), dpi=600)
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)
    print(f"At +40 V: |gm| = {abs(slope)*1000:.2f} nA/V, "
          f"2P = {two[i]:.2f}, 4PP = {four[i]:.2f} cm^2/(V s)")


if __name__ == "__main__":
    main()
