"""Generate the fetcheck device-geometry schematic as SVG (Nature style).

(a) two-probe device: the measured V_DS includes contact-resistance drops;
(b) gated four-point probe: the probes sample the channel potential
directly, excluding the contact drops.

Rerun: python examples/make_readme_schematic.py
Output: docs/figures/fig_device_schematic.svg
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "savefig.dpi": 600,
    "savefig.bbox": "tight",
})

GATE, DIEL, CHAN, METAL, PROBE, RC = ("#5a5a5a", "#cfe3f0", "#4DBBD5",
                                      "#E8C468", "#F39B7F", "#DC0000")

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def save_svg(fig, path):
    """Write an editable SVG with stable LF endings and no trailing spaces."""
    fig.savefig(path)
    cleaned = "\n".join(line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)

fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6))
fig.subplots_adjust(wspace=0.12, left=0.02, right=0.98, top=0.86, bottom=0.06)


def device(a, probes=False):
    """Draw one bottom-gate top-contact FET cross-section."""
    a.set_xlim(0, 10)
    a.set_ylim(0, 6)
    a.axis("off")
    a.add_patch(Rectangle((0.4, 0.3), 9.2, 0.9, fc=GATE, ec="none"))
    a.text(5.0, 0.75, "gate", color="w", ha="center", va="center", fontsize=8.5)
    a.add_patch(Rectangle((0.4, 1.2), 9.2, 1.0, fc=DIEL, ec="none"))
    a.text(5.0, 1.7, "dielectric", color="0.35", ha="center", va="center",
           fontsize=8.5)
    a.add_patch(Rectangle((0.4, 2.2), 9.2, 0.55, fc=CHAN, ec="none"))
    a.text(5.0, 2.47, "channel", color="#173e4b", ha="center",
           va="center", fontsize=8.5)
    # source / drain
    a.add_patch(Rectangle((0.8, 2.2), 1.3, 1.3, fc=METAL, ec="0.55", lw=0.5))
    a.add_patch(Rectangle((7.9, 2.2), 1.3, 1.3, fc=METAL, ec="0.55", lw=0.5))
    a.text(1.45, 3.75, "S", ha="center", fontsize=10, weight="bold")
    a.text(8.55, 3.75, "D", ha="center", fontsize=10, weight="bold")
    if probes:
        a.add_patch(Rectangle((3.7, 2.2), 0.45, 1.05, fc=PROBE, ec="0.55",
                              lw=0.5))
        a.add_patch(Rectangle((5.85, 2.2), 0.45, 1.05, fc=PROBE, ec="0.55",
                              lw=0.5))
        a.text(3.92, 3.5, "P2", ha="center", fontsize=8.5)
        a.text(6.08, 3.5, "P1", ha="center", fontsize=8.5)


# ---------------- (a) two-probe ----------------
a = axes[0]
device(a)
# contact resistance symbols at the S/D channel interfaces
for x in (2.1, 7.9):
    a.add_patch(Circle((x, 2.75), 0.34, fc="white", ec=RC, lw=1.3, zorder=5))
    a.text(x, 2.75, "$R_C$", ha="center", va="center", fontsize=6.5,
           color=RC, zorder=6)
ar = FancyArrowPatch((1.45, 4.35), (8.55, 4.35), arrowstyle="<->",
                     color="0.25", lw=1.0, mutation_scale=11)
a.add_patch(ar)
a.text(5.0, 4.55, "measured $V_{DS}$", ha="center", fontsize=8.5)
a.text(5.0, 5.35,
       "$V_{DS}$ = $V_{channel}$ + $I_{DS}\\,(R_{C,S} + R_{C,D})$",
       ha="center", fontsize=8.5, color=RC)
a.text(0.15, 5.9, "(a) two-probe (2P)", fontsize=10, weight="bold")

# ---------------- (b) four-point probe ----------------
a = axes[1]
device(a, probes=True)
# voltmeter between probes
a.plot([3.92, 5.0], [3.25, 4.2], color="0.4", lw=0.8)
a.plot([6.08, 5.0], [3.25, 4.2], color="0.4", lw=0.8)
a.add_patch(Circle((5.0, 4.5), 0.38, fc="white", ec="0.25", lw=1.1))
a.text(5.0, 4.5, "V", ha="center", va="center", fontsize=10)
a.text(5.0, 5.27, "Voltage drop across the channel segment",
       ha="center", va="center", fontsize=8.5, color="#007560")
a.text(0.15, 5.9, "(b) gated four-point probe (4PP)", fontsize=10,
       weight="bold")

save_svg(fig, OUT / "fig_device_schematic.svg")
fig.savefig(OUT / "fig_device_schematic.pdf")
fig.savefig(OUT / "fig_device_schematic.png", dpi=600)
plt.close(fig)
print("saved", OUT / "fig_device_schematic.svg")
