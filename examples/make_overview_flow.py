"""Generate the animated README overview and static companion assets.

Visual language follows the companion Organic Thermoelectric Database:
navy gradient, dotted field, rounded dark cards and restrained line icons.
The workflow itself is literature record -> evidence gates -> deterministic
re-extraction -> audit report. No numerical results are introduced.
"""

from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle
import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

TEXT, MUTED = "#f1f7ff", "#c5d9e9"
MINT, CYAN, LAVENDER, GOLD = "#96e9dc", "#83d1fc", "#cfc2ff", "#ffda91"
CARD, CARD_ACTIVE, BORDER = "#132c41", "#1d3d54", "#4c798e"
CARDS = [
    ("1  INPUT", "$I_D(V_G)$ • geometry", "DOI • conditions", CYAN),
    ("2  CHECK", "GCA • bias", "curves • probes", GOLD),
    ("3  CALCULATE", "2P • effective", "gated 4PP", MINT),
    ("4  REPORT", r"verdict • corrected $\mu$", "checks • provenance", LAVENDER),
]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Arial", "Helvetica", "DejaVu Sans"],
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "mathtext.default": "regular",
})


def line(ax, xs, ys, color, width=1.4):
    ax.plot(xs, ys, transform=ax.transAxes, color=color, lw=width,
            solid_capstyle="round", solid_joinstyle="round", zorder=4)


def icon(ax, kind, x, y, color):
    """Draw a compact line icon in axes coordinates."""
    if kind == 0:  # document
        ax.add_patch(Rectangle((x, y), .025, .072, transform=ax.transAxes,
                               fill=False, ec=color, lw=1.4, zorder=4))
        for offset in (.022, .040):
            line(ax, [x + .005, x + .019], [y + offset, y + offset], color)
    elif kind == 1:  # evidence checklist
        ax.add_patch(Rectangle((x, y), .027, .072, transform=ax.transAxes,
                               fill=False, ec=color, lw=1.4, zorder=4))
        for offset in (.020, .041):
            line(ax, [x + .005, x + .008, x + .011],
                 [y + offset, y + offset - .007, y + offset + .005], color)
            line(ax, [x + .014, x + .022], [y + offset, y + offset], color)
    elif kind == 2:  # transfer curve
        line(ax, [x, x, x + .034], [y + .067, y, y], color)
        line(ax, [x + .003, x + .010, x + .017, x + .024, x + .032],
             [y + .055, y + .048, y + .038, y + .020, y + .006], color, 1.8)
    else:  # audit report with approval mark
        ax.add_patch(Rectangle((x, y), .028, .072, transform=ax.transAxes,
                               fill=False, ec=color, lw=1.4, zorder=4))
        line(ax, [x + .005, x + .019], [y + .052, y + .052], color)
        line(ax, [x + .005, x + .016], [y + .034, y + .034], color)
        line(ax, [x + .006, x + .011, x + .023],
             [y + .016, y + .006, y + .024], MINT, 1.8)


def draw(active, poster=False):
    fig = plt.figure(figsize=(11.0, 2.5), facecolor="#10192c")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")
    gradient = np.linspace(0, 1, 512).reshape(1, -1)
    cmap = LinearSegmentedColormap.from_list("navy", ["#142d40", "#10192c"])
    ax.imshow(gradient, extent=(0, 1, 0, 1), aspect="auto", cmap=cmap,
              transform=ax.transAxes, zorder=-20)
    gx, gy = np.meshgrid(np.arange(.015, 1, .026), np.arange(.025, 1, .070))
    ax.scatter(gx.ravel(), gy.ravel(), s=1.6, color="#83c6d7", alpha=.18,
               transform=ax.transAxes, zorder=-10, linewidths=0)
    ax.add_patch(FancyBboxPatch(
        (.001, .002), .998, .996, transform=ax.transAxes,
        boxstyle="round,pad=0,rounding_size=0.015", fill=False,
        ec="#3c5870", lw=1.0, zorder=8))

    fig.text(.04, .94, "FETCHECK  ·  HOW IT WORKS",
             fontsize=10.5, weight="bold", color=MINT, va="top")
    fig.text(.04, .82, "From FET literature to reliable mobility",
             fontsize=20, weight="bold", color=TEXT, va="top")
    fig.text(.04, .69, "Deterministic checks. Original values preserved.",
             fontsize=10.5, color=MUTED, va="top")

    xs = [.035, .280, .525, .770]
    width, y, height = .205, .19, .38
    for index, (x, card) in enumerate(zip(xs, CARDS)):
        title, line1, line2, color = card
        enabled = poster or index <= active
        current = index == active and not poster
        patch = FancyBboxPatch(
            (x, y), width, height, transform=ax.transAxes,
            boxstyle="round,pad=0.006,rounding_size=0.012",
            facecolor=CARD_ACTIVE if current else CARD,
            edgecolor=color if enabled else BORDER, lw=2.3 if current else 1.1,
            zorder=2)
        ax.add_patch(patch)
        fig.text(x + .015, y + .287, title, fontsize=10.5, weight="bold",
                 color=color if enabled else MUTED, va="center", zorder=5)
        fig.text(x + .015, y + .155, line1, fontsize=11.5, color=TEXT,
                 va="center", zorder=5)
        fig.text(x + .015, y + .072, line2, fontsize=9.5, color=MUTED,
                 va="center", zorder=5)
        icon(ax, index, x + width - .044, y + .235, color if enabled else MUTED)
        if index < 3:
            arrow_color = MINT if poster or index < active else BORDER
            ax.add_patch(FancyArrowPatch(
                (x + width + .005, y + height / 2),
                (xs[index + 1] - .005, y + height / 2),
                transform=ax.transAxes, arrowstyle="-|>", mutation_scale=14,
                color=arrow_color, lw=1.4, zorder=3))

    fig.text(.50, .065, "No unverified corrections.",
             ha="center", va="center", fontsize=10.5, color=MINT, weight="bold")
    return fig


def normalize_svg(path):
    cleaned = "\n".join(line.rstrip() for line in
                        path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)


# Static final overview. SVG/PDF retain editable text; the gradient is a background.
fig = draw(3, poster=True)
fig.savefig(OUT / "overview_flow.png", dpi=300, facecolor=fig.get_facecolor())
fig.savefig(OUT / "overview_flow.pdf", facecolor=fig.get_facecolor())
fig.savefig(OUT / "overview_flow.svg", facecolor=fig.get_facecolor())
normalize_svg(OUT / "overview_flow.svg")
plt.close(fig)

# Animated highlight: fixed layout, one action per step, long final hold.
frames = []
for active in range(4):
    fig = draw(active)
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=300, facecolor=fig.get_facecolor())
    plt.close(fig)
    buffer.seek(0)
    image = Image.open(buffer).convert("RGB")
    gif_height = round(image.height * 1320 / image.width)
    image = image.resize((1320, gif_height), Image.Resampling.LANCZOS)
    frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE).copy())
    buffer.close()
frames[0].save(OUT / "overview_flow.gif", save_all=True, append_images=frames[1:],
               duration=[1100, 1100, 1300, 3000], loop=0, optimize=False,
               disposal=2)
print("saved", OUT / "overview_flow.gif")
