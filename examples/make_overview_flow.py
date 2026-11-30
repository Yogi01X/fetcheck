"""Generate the animated README overview and static companion assets.

The figure explains the fetcheck workflow without introducing numerical results:
literature record -> evidence gates -> deterministic re-extraction -> audit report.
"""

from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK, GRAY = "#1b252d", "#65717a"
BLUE, ORANGE, GREEN = "#245879", "#a84020", "#007560"
PALE = ["#edf3f7", "#f8f0ec", "#eaf5f1", "#eaf5f1"]
CARDS = [
    ("1  INPUT RECORD", "$I_D(V_G)$, $V_{DS}$", "geometry • DOI", BLUE),
    ("2  CHECK EVIDENCE", "GCA • bias window", "curves • probes", ORANGE),
    ("3  RE-EXTRACT", "2P apparent", "effective • gated 4PP", GREEN),
    ("4  AUDIT REPORT", r"verdict • corrected $\mu$", "check IDs • provenance", GREEN),
]
ACTIONS = [
    "Read curves, geometry and source metadata",
    "Check model applicability and the measurement window",
    "Compute 2P, effective or gated four-probe mobility",
    "Return the verdict, eligible correction and provenance",
]

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "mathtext.default": "regular",
})


def draw(active, poster=False):
    fig = plt.figure(figsize=(11.0, 3.2), facecolor="white")
    fig.text(.04, .94, "From a literature FET record to an auditable mobility report",
             fontsize=17, weight="bold", color=INK, va="top")
    fig.text(.04, .835,
             "Deterministic calculations and evidence gates; the original value is preserved.",
             fontsize=10.5, color=GRAY, va="top")
    action = ("One pipeline from source evidence to a database-ready report"
              if poster else ACTIONS[active])
    fig.text(.50, .715, action, ha="center", va="center", fontsize=12.5,
             weight="bold", color=GREEN if active == 3 or poster else CARDS[active][3])

    xs = [.035, .280, .525, .770]
    width, y, height = .205, .245, .36
    for index, (x, card) in enumerate(zip(xs, CARDS)):
        title, line1, line2, color = card
        enabled = poster or index <= active
        current = index == active and not poster
        face = PALE[index] if enabled else "#f5f6f7"
        edge = color if enabled else "#d5dbe0"
        patch = FancyBboxPatch(
            (x, y), width, height, transform=fig.transFigure,
            boxstyle="round,pad=0.008,rounding_size=0.015",
            facecolor=face, edgecolor=edge, lw=2.4 if current else 1.25)
        fig.add_artist(patch)
        text_color = color if enabled else GRAY
        fig.text(x + .018, y + .285, title, fontsize=11, weight="bold",
                 color=text_color, va="center")
        fig.text(x + .018, y + .175, line1, fontsize=12, color=INK, va="center")
        fig.text(x + .018, y + .085, line2, fontsize=10.5, color=GRAY, va="center")
        if index < 3:
            arrow_color = GREEN if poster or index < active else "#c4ccd1"
            fig.add_artist(FancyArrowPatch(
                (x + width + .006, y + height / 2),
                (xs[index + 1] - .006, y + height / 2),
                transform=fig.transFigure, arrowstyle="-|>", mutation_scale=15,
                color=arrow_color, lw=1.4))

    fig.text(.50, .09,
             "Missing or inapplicable evidence is reported explicitly; no unverified value becomes a correction.",
             ha="center", va="center", fontsize=10.5, color=INK)
    return fig


def normalize_svg(path):
    cleaned = "\n".join(line.rstrip() for line in
                        path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)


# Static final overview.
fig = draw(3, poster=True)
fig.savefig(OUT / "overview_flow.png", dpi=300, bbox_inches="tight")
fig.savefig(OUT / "overview_flow.pdf", bbox_inches="tight")
fig.savefig(OUT / "overview_flow.svg", bbox_inches="tight")
normalize_svg(OUT / "overview_flow.svg")
plt.close(fig)

# Animated highlight: fixed layout, one action per step, long final hold.
frames = []
for active in range(4):
    fig = draw(active)
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=300, facecolor="white")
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
