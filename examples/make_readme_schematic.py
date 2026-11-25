"""Generate the static fetcheck device-geometry schematic as PNG/SVG/PDF.

Two gated measurements, drawn with realistic wiring:
(a) two-probe (2P): V_SD is applied across S-D, and the terminal voltage
includes both contact drops;
(b) gated four-probe (4PP): the same S-D bias is used, while VP1 and VP2
measure the voltage across a channel segment with a high-impedance
voltmeter. Contact resistance is drawn at the contact-channel interfaces.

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

GATE, DIEL, CHAN, INTERFACE, METAL, META_EC, RC, WIRE = (
    "#64748b", "#d5e4ee", "#4DBBD5", "#007C67", "#E3C46B", "#8a6d2b",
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
    ax.plot([x, x], [y, y - 0.22], color=WIRE, lw=0.9)
    for i, width in enumerate((0.26, 0.16, 0.06)):
        ax.plot([x - width, x + width],
                [y - 0.22 - i * 0.09, y - 0.22 - i * 0.09],
                color=WIRE, lw=0.9)


def stack(ax):
    """Draw the bottom-gate, top-contact device stack."""
    ax.add_patch(Rectangle((1.0, 0.5), 8.0, 0.7, fc=GATE, ec="none"))
    ax.text(5.0, 0.85, "gate electrode", color="white", ha="center",
            va="center", fontsize=8)
    ax.plot([9.0, 9.85], [0.85, 0.85], color=WIRE, lw=0.9)
    ax.add_patch(Circle((9.85, 0.85), 0.34, fc="white", ec=WIRE, lw=0.9))
    ax.text(9.85, 0.85, "$V_G$", ha="center", va="center", fontsize=8)
    ax.add_patch(Rectangle((1.0, 1.2), 8.0, 0.75, fc=DIEL, ec="none"))
    ax.text(5.0, 1.575, "dielectric (SiO$_2$)", ha="center", va="center",
            fontsize=8, color="0.35")
    ax.add_patch(Rectangle((1.0, 1.95), 8.0, 0.6, fc=CHAN, ec="none"))
    ax.text(5.0, 2.4, "semiconductor channel", ha="center", va="center",
            fontsize=8, color="#173e4b")
    # The conducting channel forms at this interface; no separate label needed.
    ax.add_patch(Rectangle((1.0, 1.95), 8.0, 0.1, fc=INTERFACE, ec="none"))
    for x, label in ((1.1, "S"), (7.85, "D")):
        ax.add_patch(Rectangle((x, 1.95), 1.05, 0.95, fc=METAL,
                               ec=META_EC, lw=0.6))
    ax.text(1.625, 3.25, "S", ha="center", fontsize=10, weight="bold")
    ax.text(8.375, 3.25, "D", ha="center", fontsize=10, weight="bold")


def rc_interface(ax, x, label, dy=0.18):
    """Draw contact resistance where the contact meets the channel."""
    xs = [x - 0.35, x - 0.23, x - 0.11, x + 0.01, x + 0.13, x + 0.25]
    ys = [2.02, 2.02 + dy, 2.02 - dy, 2.02 + dy, 2.02 - dy, 2.02]
    ax.plot(xs, ys, color=RC, lw=1.1, solid_joinstyle="miter")
    ax.text(x - 0.05, 2.68, label, ha="center", fontsize=7.5,
            color=RC, weight="bold")


def bias_wiring(ax, y, note):
    """Connect S and D to the bias source, with the source grounded."""
    ax.plot([1.625, 1.625], [3.1, y], color=WIRE, lw=0.9)
    ax.plot([8.375, 8.375], [3.1, y], color=WIRE, lw=0.9)
    ax.plot([1.625, 8.375], [y, y], color=WIRE, lw=0.9)
    ax.plot([0.85, 1.625], [y, y], color=WIRE, lw=0.9)
    ground(ax, 0.85, y)
    ax.add_patch(Circle((5.0, y), 0.32, fc="white", ec=WIRE, lw=0.9))
    ax.text(5.0, y, "$V_{SD}$", ha="center", va="center", fontsize=8)
    ax.text(5.0, y - 0.5, note, ha="center", va="top", fontsize=8,
            color="0.3")


fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.0))
fig.subplots_adjust(wspace=0.30, left=0.02, right=0.98, top=0.87,
                    bottom=0.05)
for ax, title in zip(axes, ("(a) two-probe (2P)",
                            "(b) gated four-probe (4PP)")):
    ax.set_xlim(-0.6, 10.6)
    ax.set_ylim(-0.45, 5.3)
    ax.axis("off")
    ax.text(0.0, 5.28, title, fontsize=10, weight="bold", va="top",
            ha="left")
    stack(ax)
    rc_interface(ax, 2.35, "$R_{C,S}$")
    rc_interface(ax, 7.65, "$R_{C,D}$")

# (a) Terminal measurement: channel and contact drops are included.
a = axes[0]
bias_wiring(a, 4.5, "bias applied across S\u2013D")
a.text(5.0, -0.12, "$V_{DS}=V_{ch}+I_{DS}\\,(R_{C,S}+R_{C,D})$",
       ha="center", va="bottom", fontsize=8, color=RC)
a.text(5.0, -0.38, "the terminal reading includes both contact drops",
       ha="center", va="bottom", fontsize=8, color="0.35")

# (b) The bias is unchanged; only the voltage measurement moves to VP1/VP2.
a = axes[1]
bias_wiring(a, 4.5, "the same bias across S\u2013D")
for x, label in ((3.6, "$V_{P1}$"), (6.1, "$V_{P2}$")):
    a.add_patch(Rectangle((x, 1.95), 0.3, 0.95, fc=METAL, ec=META_EC,
                          lw=0.6))
    a.text(x + 0.15, 3.42, label, ha="center", fontsize=9)
a.plot([3.75, 4.66], [2.9, 3.32], color=WIRE, lw=0.8)
a.plot([6.25, 5.34], [2.9, 3.32], color=WIRE, lw=0.8)
a.add_patch(Circle((5.0, 3.55), 0.28, fc="white", ec=WIRE, lw=0.9))
a.text(5.0, 3.55, "V", ha="center", va="center", fontsize=10)
a.text(5.0, -0.12, "voltmeter reads $V_{12}=V_{P1}-V_{P2}$",
       ha="center", va="bottom", fontsize=8, color="#007560")
a.text(5.0, -0.38, "contact drops excluded; probes draw no current",
       ha="center", va="bottom", fontsize=8, color="0.35")

save_svg(fig, OUT / "fig_device_schematic.svg")
fig.savefig(OUT / "fig_device_schematic.pdf")
fig.savefig(OUT / "fig_device_schematic.png", dpi=600)
plt.close(fig)
print("saved", OUT / "fig_device_schematic.png")
