"""Generate the static fetcheck device-geometry schematic as PNG/SVG/PDF.

Two gated measurements with realistic wiring:
(a) two-probe (2P): V_SD is applied across S-D, and the terminal voltage
includes both contact drops;
(b) gated four-probe (4PP): the same S-D bias is used, while VP1 and VP2
measure a channel-segment voltage with a high-impedance voltmeter.

Contact resistance is drawn exactly at the electrode-channel interfaces.
The gate and source bias supplies are referenced to ground. Circles are
drawn with equal aspect ratio and wires terminate at their boundaries.

Rerun: python examples/make_readme_schematic.py
Output: docs/figures/fig_device_schematic.{png,svg,pdf}
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "savefig.dpi": 600,
    "savefig.bbox": "tight",
    "mathtext.default": "regular",
})

GATE, DIEL, CHAN, METAL, META_EC, RC, WIRE = (
    "#64748b", "#d5e4ee", "#4DBBD5", "#E3C46B", "#8a6d2b",
    "#C0392B", "#3d3d3d")
OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def save_svg(fig, path):
    """Write an editable SVG with stable LF endings and no trailing spaces."""
    fig.savefig(path)
    cleaned = "\n".join(line.rstrip() for line in
                        path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)


def ground(ax, x, y):
    """Draw a ground symbol downwards from (x, y)."""
    ax.plot([x, x], [y, y - 0.22], color=WIRE, lw=0.9)
    for i, width in enumerate((0.26, 0.16, 0.06)):
        ax.plot([x - width, x + width],
                [y - 0.22 - i * 0.09, y - 0.22 - i * 0.09],
                color=WIRE, lw=0.9)


def stack(ax):
    """Draw the bottom-gate, top-contact stack with a uniform channel."""
    ax.add_patch(Rectangle((1.0, 0.65), 8.0, 0.6, fc=GATE, ec="none"))
    ax.text(5.0, 0.95, "gate electrode", color="white", ha="center",
            va="center", fontsize=8)
    # Gate supply: wire ends at the circle boundary; the other side is grounded.
    ax.plot([9.0, 9.53], [0.95, 0.95], color=WIRE, lw=0.9)
    ax.add_patch(Circle((9.85, 0.95), 0.32, fc="white", ec=WIRE, lw=0.9))
    ax.text(9.85, 0.95, "$V_G$", ha="center", va="center", fontsize=8)
    ax.plot([9.85, 9.85], [0.63, 0.48], color=WIRE, lw=0.9)
    ground(ax, 9.85, 0.48)
    ax.add_patch(Rectangle((1.0, 1.25), 8.0, 0.75, fc=DIEL, ec="none"))
    ax.text(5.0, 1.625, "dielectric (SiO$_2$)", ha="center", va="center",
            fontsize=8, color="0.35")
    ax.add_patch(Rectangle((1.0, 2.0), 8.0, 0.6, fc=CHAN, ec="none"))
    ax.text(5.0, 2.38, "semiconductor channel", ha="center", va="center",
            fontsize=8, color="#173e4b")
    for x in (1.1, 7.85):
        ax.add_patch(Rectangle((x, 2.0), 1.05, 0.95, fc=METAL,
                               ec=META_EC, lw=0.6))
    ax.text(1.625, 3.18, "S", ha="center", fontsize=10, weight="bold")
    ax.text(8.375, 3.18, "D", ha="center", fontsize=10, weight="bold")


def rc_interface(ax, x, label, dy=0.16):
    """Draw R_C exactly across an electrode-channel interface at x."""
    xs = [x - 0.30, x - 0.20, x - 0.10, x, x + 0.10, x + 0.20, x + 0.30]
    ys = [2.06, 2.06 + dy, 2.06 - dy, 2.06 + dy, 2.06 - dy,
          2.06 + dy, 2.06]
    ax.plot(xs, ys, color=RC, lw=1.1, solid_joinstyle="miter")
    # Labels sit below the interface, clear of the electrode and channel text.
    ax.text(x, 1.70, label, ha="center", va="center", fontsize=7.5,
            color=RC, weight="bold")


def bias_wiring(ax, y=4.55):
    """Apply V_SD across S-D; wires stop at the supply-circle boundary."""
    ax.plot([1.625, 1.625], [3.0, y], color=WIRE, lw=0.9)
    ax.plot([8.375, 8.375], [3.0, y], color=WIRE, lw=0.9)
    ax.plot([1.625, 4.68], [y, y], color=WIRE, lw=0.9)
    ax.plot([5.32, 8.375], [y, y], color=WIRE, lw=0.9)
    ax.plot([0.85, 1.625], [y, y], color=WIRE, lw=0.9)
    ground(ax, 0.85, y)
    ax.add_patch(Circle((5.0, y), 0.32, fc="white", ec=WIRE, lw=0.9))
    ax.text(5.0, y, "$V_{SD}$", ha="center", va="center", fontsize=8)


fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.0))
fig.subplots_adjust(wspace=0.28, left=0.02, right=0.98, top=0.88,
                    bottom=0.05)
for ax, title in zip(axes, ("(a) two-probe (2P)",
                            "(b) gated four-probe (4PP)")):
    ax.set_xlim(-0.6, 10.6)
    ax.set_ylim(-0.65, 5.35)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    ax.text(0.0, 5.28, title, fontsize=10, weight="bold", va="top",
            ha="left")
    stack(ax)
    # S contact ends at x=2.15; D contact starts at x=7.85.
    rc_interface(ax, 2.15, "$R_{C,S}$")
    rc_interface(ax, 7.85, "$R_{C,D}$")
    bias_wiring(ax)

# (a) The terminal voltage contains the channel and contact contributions.
axes[0].text(5.0, -0.38, "$V_{DS}=V_{ch}+I_{DS}\\,(R_{C,S}+R_{C,D})$",
             ha="center", va="bottom", fontsize=8, color=RC)

# (b) VP1/VP2 and the voltmeter are added without changing the S-D bias.
a = axes[1]
for x, label in ((3.6, "$V_{P1}$"), (6.1, "$V_{P2}$")):
    a.add_patch(Rectangle((x, 2.0), 0.3, 0.95, fc=METAL, ec=META_EC,
                          lw=0.6))
    a.text(x + 0.15, 3.25, label, ha="center", fontsize=9)
# Wires terminate on the lower-left and lower-right voltmeter boundary.
a.plot([3.75, 4.80], [2.95, 3.44], color=WIRE, lw=0.8)
a.plot([6.25, 5.20], [2.95, 3.44], color=WIRE, lw=0.8)
a.add_patch(Circle((5.0, 3.65), 0.28, fc="white", ec=WIRE, lw=0.9))
a.text(5.0, 3.65, "V", ha="center", va="center", fontsize=10)
a.text(5.0, -0.38, "$V_{12}=V_{P1}-V_{P2}$", ha="center", va="bottom",
       fontsize=8, color="#007560")

save_svg(fig, OUT / "fig_device_schematic.svg")
fig.savefig(OUT / "fig_device_schematic.pdf")
fig.savefig(OUT / "fig_device_schematic.png", dpi=600)
plt.close(fig)
print("saved", OUT / "fig_device_schematic.png")
