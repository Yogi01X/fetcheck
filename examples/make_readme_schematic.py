"""Generate the fetcheck device-geometry schematic: animated GIF + static
PNG/SVG/PDF from the same drawing code.

Story (loop): the device stack assembles, the contact-resistance interfaces
light up, the S-D bias is applied and carriers flow along the accumulation
layer, the 4PP probes and voltmeter join, and the equivalent circuit fills
in. The static exports show the final frame and keep all text editable in
the SVG.

(a) two-probe (2P) gated measurement: the bias is applied across S-D and
the terminal voltage V_DS includes both contact drops; the contact
resistance sits at the contact-channel interfaces.
(b) gated four-probe (4PP): the same bias is applied across S-D, while
two narrow voltage probes VP1 and VP2 sense the potential drop across a
channel segment, excluding the contact regions.
(c) the equivalent series circuit: R_C,S and R_C,D are interface
elements, not channel elements.

Rerun: python examples/make_readme_schematic.py   (needs pillow)
Output: docs/figures/fig_device_schematic.{gif,png,svg,pdf}
"""

from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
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

GATE, DIEL, CHAN, ACCUM, METAL, META_EC, RC, WIRE, DOT = (
    "#64748b", "#d5e4ee", "#4DBBD5", "#007C67", "#E3C46B", "#8a6d2b",
    "#C0392B", "#3d3d3d", "#E64B35")

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
FPS = 10


def save_svg(fig, path):
    """Write an editable SVG with stable LF endings and no trailing spaces."""
    fig.savefig(path)
    cleaned = "\n".join(line.rstrip() for line in
                        path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)


def ground(ax, x, y):
    ax.plot([x, x], [y, y - 0.22], color=WIRE, lw=0.9)
    for i, w in enumerate((0.26, 0.16, 0.06)):
        ax.plot([x - w, x + w], [y - 0.22 - i * 0.09, y - 0.22 - i * 0.09],
                color=WIRE, lw=0.9)


def stack(ax):
    """Bottom-gate top-contact stack: gate, dielectric, channel, accumulation
    layer at the dielectric-channel interface. Contacts are drawn separately
    so the animation can assemble the device in stages."""
    ax.add_patch(Rectangle((1.0, 0.5), 8.0, 0.7, fc=GATE, ec="none"))
    ax.text(5.0, 0.85, "gate electrode", color="white", ha="center",
            va="center", fontsize=8)
    ax.plot([9.0, 9.85], [0.85, 0.85], color=WIRE, lw=0.9)
    ax.add_patch(Circle((9.85, 0.85), 0.34, fc="white", ec=WIRE, lw=0.9))
    ax.text(9.85, 0.85, "$V_G$", ha="center", va="center", fontsize=8)
    ax.text(5.0, 0.12, "$V_{GS}$ applied to the gate (gated measurement)",
            ha="center", va="center", fontsize=7.8, color="0.3")
    ax.add_patch(Rectangle((1.0, 1.2), 8.0, 0.75, fc=DIEL, ec="none"))
    ax.text(5.0, 1.575, "dielectric (SiO$_2$)", ha="center", va="center",
            fontsize=8, color="0.35")
    ax.add_patch(Rectangle((1.0, 1.95), 8.0, 0.6, fc=CHAN, ec="none"))
    ax.text(5.0, 2.4, "semiconductor channel", ha="center", va="center",
            fontsize=8, color="#173e4b")
    ax.add_patch(Rectangle((1.0, 1.95), 8.0, 0.1, fc=ACCUM, ec="none"))
    ax.text(1.06, 1.42, "accumulation layer", ha="left", va="center",
            fontsize=6.4, color=ACCUM)


def rc_interface(ax, x, label, alpha, dy=0.18):
    """Contact resistance at the contact-channel interface."""
    xs = [x - 0.35, x - 0.23, x - 0.11, x + 0.01, x + 0.13, x + 0.25]
    ys = [2.02, 2.02 + dy, 2.02 - dy, 2.02 + dy, 2.02 - dy, 2.02]
    ax.plot(xs, ys, color=RC, lw=1.1, alpha=alpha, solid_joinstyle="miter")
    ax.text(x - 0.05, 2.68, label, ha="center", fontsize=7.5,
            color=RC, weight="bold", alpha=alpha)


def bias_wiring(ax, y, note):
    """Wires from S and D to a shared bias source, source grounded."""
    ax.plot([1.625, 1.625], [3.1, y], color=WIRE, lw=0.9)
    ax.plot([8.375, 8.375], [3.1, y], color=WIRE, lw=0.9)
    ax.plot([1.625, 5.0], [y, y], color=WIRE, lw=0.9)
    ax.plot([5.0, 8.375], [y, y], color=WIRE, lw=0.9)
    ax.plot([0.85, 1.625], [y, y], color=WIRE, lw=0.9)
    ground(ax, 0.85, y)
    ax.add_patch(Circle((5.0, y), 0.32, fc="white", ec=WIRE, lw=0.9))
    ax.text(5.0, y, "$V_{SD}$", ha="center", va="center", fontsize=8)
    ax.text(5.0, y - 0.5, note, ha="center", va="top", fontsize=7.8,
            color="0.3")


def carrier_flow(ax, phase):
    """Moving carriers along the accumulation layer once bias is applied."""
    xs = 2.45 + ((np.arange(6) / 6.0) * 5.1 + phase) % 5.1
    ax.scatter(xs, np.full_like(xs, 2.0), s=13, color=DOT, edgecolor="white",
               linewidths=0.45, zorder=6)


def captions(ax, lines, colors):
    for (text, color), y in zip(lines, (-0.12, -0.38)):
        ax.text(5.0, y, text, ha="center", va="bottom", fontsize=7.8,
                color=color)


def draw_frame(axes, state, pulse, phase):
    """Redraw all three panels from scratch for the given animation state."""
    (stack_a, stack_b), (contacts, probes, rc, wiring_a, wiring_b, volt_b,
                        dots, cap_a, cap_b), (circuit, taps, c_bias,
                                              cap_c) = state
    for a in axes:
        a.cla()
        a.set_xlim(-0.6, 10.6)
        a.set_ylim(-0.45, 5.3)
        a.axis("off")

    titles = ("(a) two-probe (2P)", "(b) gated four-probe (4PP)",
              "(c) equivalent circuit")
    for a, title in zip(axes, titles):
        a.text(0.0, 5.28, title, fontsize=10, weight="bold", va="top",
               ha="left")

    rc_alpha = 1.0
    if pulse:
        rc_alpha = 0.62 + 0.38 * (0.5 + 0.5 * np.sin(2 * np.pi * phase * 0.9))

    # ---------------- (a) two-probe ----------------
    a = axes[0]
    if stack_a:
        stack(a)
        if contacts:
            a.add_patch(Rectangle((1.1, 1.95), 1.05, 0.95, fc=METAL,
                                  ec=META_EC, lw=0.6, zorder=4))
            a.add_patch(Rectangle((7.85, 1.95), 1.05, 0.95, fc=METAL,
                                  ec=META_EC, lw=0.6, zorder=4))
            a.text(1.625, 3.25, "S", ha="center", fontsize=10, weight="bold",
                   zorder=5)
            a.text(8.375, 3.25, "D", ha="center", fontsize=10, weight="bold",
                   zorder=5)
        if rc:
            rc_interface(a, 2.35, "$R_{C,S}$", rc_alpha)
            rc_interface(a, 7.65, "$R_{C,D}$", rc_alpha)
        if wiring_a:
            bias_wiring(a, 4.5, "bias applied across S\u2013D")
        if dots:
            carrier_flow(a, phase)
        if cap_a:
            captions(a, [("$V_{DS}=V_{ch}+I_{DS}\\,(R_{C,S}+R_{C,D})$", RC),
                         ("the terminal reading includes both contact drops",
                          "0.35")], None)

    # ---------------- (b) gated four-probe ----------------
    a = axes[1]
    if stack_b:
        stack(a)
        if contacts:
            a.add_patch(Rectangle((1.1, 1.95), 1.05, 0.95, fc=METAL,
                                  ec=META_EC, lw=0.6, zorder=4))
            a.add_patch(Rectangle((7.85, 1.95), 1.05, 0.95, fc=METAL,
                                  ec=META_EC, lw=0.6, zorder=4))
            a.text(1.625, 3.25, "S", ha="center", fontsize=10, weight="bold",
                   zorder=5)
            a.text(8.375, 3.25, "D", ha="center", fontsize=10, weight="bold",
                   zorder=5)
        if probes:
            for x, label in ((3.6, "$V_{P1}$"), (6.1, "$V_{P2}$")):
                a.add_patch(Rectangle((x, 1.95), 0.3, 0.95, fc=METAL,
                                      ec=META_EC, lw=0.6, zorder=4))
                a.text(x + 0.15, 3.42, label, ha="center", fontsize=9,
                       zorder=5)
        if rc:
            rc_interface(a, 2.35, "$R_{C,S}$", rc_alpha)
            rc_interface(a, 7.65, "$R_{C,D}$", rc_alpha)
        if wiring_b:
            bias_wiring(a, 4.5, "bias still applied across S\u2013D")
        if volt_b:
            a.plot([3.75, 4.66], [2.9, 3.32], color=WIRE, lw=0.8)
            a.plot([6.25, 5.34], [2.9, 3.32], color=WIRE, lw=0.8)
            a.add_patch(Circle((5.0, 3.55), 0.28, fc="white", ec=WIRE,
                               lw=0.9))
            a.text(5.0, 3.55, "V", ha="center", va="center", fontsize=10)
        if dots:
            carrier_flow(a, phase)
        if cap_b:
            captions(a, [("voltmeter reads $V_{12}=V_{P1}-V_{P2}$", "#007560"),
                         ("contact drops excluded; probes draw no current",
                          "0.35")], None)

    # ---------------- (c) equivalent circuit ----------------
    a = axes[2]
    if circuit:
        a.plot([0.6, 1.4], [3.0, 3.0], color=WIRE, lw=0.9)
        a.text(0.45, 3.0, "S", ha="center", va="center", fontsize=10,
               weight="bold")
        a.plot([8.6, 9.4], [3.0, 3.0], color=WIRE, lw=0.9)
        a.text(9.55, 3.0, "D", ha="center", va="center", fontsize=10,
               weight="bold")
        for x, label in ((1.75, "$R_{C,S}$"), (8.25, "$R_{C,D}$")):
            xs = [x - 0.42, x - 0.26, x - 0.10, x + 0.06, x + 0.22, x + 0.38]
            ys = [3.0, 3.3, 2.7, 3.3, 2.7, 3.0]
            a.plot(xs, ys, color=RC, lw=1.1, alpha=rc_alpha)
            a.text(x, 3.68, label, ha="center", fontsize=7.5, color=RC,
                   weight="bold")
        a.add_patch(Rectangle((2.6, 2.7), 4.8, 0.6, fc="#e8f3f6", ec=WIRE,
                              lw=0.9))
        a.text(5.0, 3.0, "$R_{ch}$", ha="center", va="center", fontsize=8.5)
        a.plot([1.4, 2.6], [3.0, 3.0], color=WIRE, lw=0.9)
        a.plot([7.4, 7.83], [3.0, 3.0], color=WIRE, lw=0.9)
    if taps:
        for x in (2.6, 7.4):
            a.plot([x, x], [3.0, 2.05], color=WIRE, lw=0.8)
            a.plot(x, 2.05, "o", color=WIRE, ms=3)
        a.plot([2.6, 3.1], [2.05, 1.62], color=WIRE, lw=0.8)
        a.plot([7.4, 6.9], [2.05, 1.62], color=WIRE, lw=0.8)
        a.add_patch(Circle((5.0, 1.42), 0.3, fc="white", ec=WIRE, lw=0.9))
        a.text(5.0, 1.42, "V", ha="center", va="center", fontsize=9)
        a.text(5.0, 0.62, "measures $V_{12}$ across the\nchannel segment only",
               ha="center", va="center", fontsize=7.6, color="#007560")
    if c_bias:
        a.plot([0.6, 0.6], [3.0, 4.5], color=WIRE, lw=0.9)
        a.plot([9.4, 9.4], [3.0, 4.5], color=WIRE, lw=0.9)
        a.plot([0.6, 5.0], [4.5, 4.5], color=WIRE, lw=0.9)
        a.plot([5.0, 9.4], [4.5, 4.5], color=WIRE, lw=0.9)
        a.add_patch(Circle((5.0, 4.5), 0.32, fc="white", ec=WIRE, lw=0.9))
        a.text(5.0, 4.5, "$V_{SD}$", ha="center", va="center", fontsize=8)
        a.text(5.0, 4.0, "bias applied to S\u2013D", ha="center", va="top",
               fontsize=7.8, color="0.3")
    if cap_c:
        captions(a, [("$R_C$ sits at the contact-channel interfaces", RC)],
                 None)

    return axes


def state_at(frame):
    """Animation story: assemble the devices, apply bias, measure, repeat."""
    f = frame % 90
    on = lambda start: f >= start  # noqa: E731
    state = (
        (on(0), on(0)),                                   # stacks
        (on(6), on(10), on(14), on(26), on(40), on(40),   # a/b elements
         on(32), on(32), on(48)),                          # dots, captions
        (on(20), on(56), on(56), on(64)),                  # circuit elements
    )
    pulse = 14 <= f < 20 or f >= 32
    phase = max(f - 32, 0) * 0.09
    return state, pulse, phase


fig, axes = plt.subplots(1, 3, figsize=(8.6, 3.0),
                         gridspec_kw={"width_ratios": [0.335, 0.335, 0.33]})
fig.subplots_adjust(wspace=0.30, left=0.015, right=0.985, top=0.87,
                    bottom=0.05)

# Static exports: the final assembled state.
draw_frame(axes, state_at(89)[0], False, 0.0)
save_svg(fig, OUT / "fig_device_schematic.svg")
fig.savefig(OUT / "fig_device_schematic.pdf")
fig.savefig(OUT / "fig_device_schematic.png", dpi=600)

# Animated GIF for the README.
GIF_DPI = 940 / fig.get_size_inches()[0]
anim = FuncAnimation(fig, lambda i: draw_frame(axes, *state_at(i)),
                     frames=180, interval=1000 // FPS, blit=False)
anim.save(OUT / "fig_device_schematic.gif", writer=PillowWriter(fps=FPS),
          dpi=GIF_DPI)
plt.close(fig)
print("saved", OUT / "fig_device_schematic.gif")
