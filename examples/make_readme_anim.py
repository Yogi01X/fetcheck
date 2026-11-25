"""Generate an easy-to-follow fetcheck README animation (GIF).

Four steps, with fixed axes and one message per step:
1. Read the transfer curve.
2. Convert its local slope to two-probe mobility.
3. Increase contact resistance and watch the 2P result move.
4. Add VP1/VP2: gated 4PP Hofstein extraction recovers the model input.

Rerun: python examples/make_readme_anim.py   (needs pillow)
Output: docs/figures/anim_rc_sweep.gif and a static poster in PNG/SVG/PDF.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import mobility, synth  # noqa: E402

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "font.size": 10,
    "axes.labelsize": 10,
    "axes.titlesize": 11,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.labelsize": 9,
    "ytick.labelsize": 9,
    "legend.fontsize": 8.5,
    "legend.frameon": False,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "savefig.dpi": 600,
    "mathtext.default": "regular",
})

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
BLUE, ORANGE, RED, GREEN, INK, GRAY = (
    "#245982", "#C65D21", "#B5392F", "#007C67", "#1b252d", "#65717a")
VG = np.arange(100.0, -41.0, -2.0)
VTH, VDS = 94.0, -3.0
OV = np.maximum(VTH - VG, 0.0)
MU_TRUE = synth.mu_true(OV)
ANCHOR_VG = 40.0
ANCHOR = int(np.argmin(np.abs(VG - ANCHOR_VG)))
MAX_SCALE = 1.0


def transfer_4pp_scaled(vg, vds, scale):
    """Terminal current and internal probe potentials for one R_C scale."""
    ov = np.maximum(VTH - np.asarray(vg, dtype=float), 0.0)
    rc = scale * synth.rc_w_true(ov) / synth.W4
    rc_s, rc_d = synth.SRC_FRAC * rc, (1 - synth.SRC_FRAC) * rc
    current = synth.gca_j(ov, abs(vds), synth.L4, synth.W4, rc_s, rc_d)
    v_near = synth.chan_v(ov, current, synth.PROBE_EDGE, synth.L4,
                          synth.W4, rc_s)
    v_far = synth.chan_v(ov, current, synth.L4 - synth.PROBE_EDGE,
                         synth.L4, synth.W4, rc_s)
    return -current, -(current * rc_s + v_far), -(current * rc_s + v_near)


def transfer_2p_scaled(vg, vds, scale):
    return transfer_4pp_scaled(vg, vds, scale)[0]


ids4, vp1, vp2 = transfer_4pp_scaled(VG, VDS, MAX_SCALE)
_, mu4 = mobility.hofstein_4pp(VG, ids4, vp1, vp2, VTH,
                               synth.D4P, synth.W4, synth.CI)
valid4 = np.isfinite(mu4) & (VG <= 80.0)
np.testing.assert_allclose(mu4[valid4], MU_TRUE[valid4], rtol=1e-9)
VG4, MU4 = VG[valid4], mu4[valid4]

fig, (ax_i, ax_mu) = plt.subplots(1, 2, figsize=(9.0, 4.35))
fig.subplots_adjust(left=0.075, right=0.975, top=0.68, bottom=0.17,
                    wspace=0.28)
fig.text(0.075, 0.955, "Why two-probe mobility can be wrong",
         fontsize=16, weight="bold", color=INK, va="top")
fig.text(0.075, 0.895,
         r"One synthetic device  |  $V_{DS}=-3$ V  |  "
         r"$L=600$ µm, $W=120$ µm",
         fontsize=9.5, color=GRAY, va="top")
step_positions = (0.16, 0.39, 0.63, 0.85)
step_labels = ("1  Transfer curve", "2  Slope → 2P",
               "3  Contact problem", "4  4PP solution")
step_texts = [fig.text(x, 0.815, label, ha="center", va="center",
                       fontsize=10, color="#b5bec4")
              for x, label in zip(step_positions, step_labels)]
stage_text = fig.text(0.5, 0.745, "", ha="center", va="center",
                      fontsize=12.5, weight="bold")
takeaway = fig.text(0.5, 0.055, "", ha="center", va="center",
                    fontsize=10.5, color=INK)

for ax, xlabel in ((ax_i, r"$V_G$ (V)"), (ax_mu, r"$V_G$ (V)")):
    ax.set_xlim(-40, 100)
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", color="#e7ecef", lw=0.7)
    ax.set_axisbelow(True)
ax_i.set_ylim(0, 3.5)
ax_i.set_ylabel(r"$|I_D|$ (µA)")
ax_i.set_title("A  Measured terminal current", loc="left", weight="bold")
ax_mu.set_ylim(0, 6)
ax_mu.set_ylabel(r"$\mu$ (cm$^2$ V$^{-1}$ s$^{-1}$)")
ax_mu.set_title("B  Mobility obtained from the same device", loc="left",
                weight="bold")

ideal_i, = ax_i.plot(VG, np.abs(transfer_2p_scaled(VG, VDS, 0.0)) * 1e6,
                     color=INK, lw=1.6, label="contact-free current")
terminal_i, = ax_i.plot([], [], color=RED, lw=2.0,
                        label="terminal current with $R_C$")
tangent, = ax_i.plot([], [], "--", color=ORANGE, lw=1.8,
                     label="local slope $g_m$")
anchor_i, = ax_i.plot([], [], "o", color=ORANGE, ms=5.5,
                      mec="white", mew=0.7)
true_mu, = ax_mu.plot(VG, MU_TRUE, color=INK, lw=1.6,
                      label="model input $\\mu(V_G)$")
mu2_line, = ax_mu.plot([], [], color=RED, lw=2.0,
                       label="2P from transfer slope")
anchor_mu, = ax_mu.plot([], [], "o", color=ORANGE, ms=5.5,
                        mec="white", mew=0.7)
mu4_line, = ax_mu.plot([], [], "o", color=GREEN, ms=3.5, mfc="white",
                       mew=1.1, label="4PP Hofstein (Eq. 8)")
placeholder = ax_mu.text(0.5, 0.52, "Next: use the transfer-curve slope\n"
                         "to calculate two-probe mobility",
                         transform=ax_mu.transAxes, ha="center", va="center",
                         fontsize=10, color=GRAY)
value_box = ax_mu.text(0.05, 0.07, "", transform=ax_mu.transAxes,
                       ha="left", va="bottom", fontsize=9.5,
                       bbox=dict(boxstyle="round,pad=0.4", fc="white",
                                 ec="#ccd5da", lw=0.8))
scale_box = ax_i.text(0.05, 0.08, "", transform=ax_i.transAxes,
                      ha="left", va="bottom", fontsize=9.5, color=RED,
                      bbox=dict(boxstyle="round,pad=0.35", fc="white",
                                ec="#e2c3bd", lw=0.8))
probe_note = ax_i.text(0.05, 0.08, "", transform=ax_i.transAxes,
                       ha="left", va="bottom", fontsize=9.5, color=GREEN,
                       bbox=dict(boxstyle="round,pad=0.35", fc="white",
                                 ec="#b8d8ce", lw=0.8))

frames = (
    [(1, 0.02, 0.0)] * 26
    + [(2, 0.02, float(f)) for f in np.linspace(0, 1, 14)]
    + [(2, 0.02, 1.0)] * 20
    + [(3, float(s), 0.0) for s in np.geomspace(0.02, MAX_SCALE, 42)]
    + [(3, MAX_SCALE, 0.0)] * 16
    + [(4, MAX_SCALE, float(f)) for f in np.linspace(0, 1, 28)]
    + [(4, MAX_SCALE, 1.0)] * 34
)
last_legend_stage = None


def frame(state):
    global last_legend_stage
    stage, scale, reveal = state
    ids = transfer_2p_scaled(VG, VDS, scale)
    current = np.abs(ids) * 1e6
    _, mu2 = mobility.derivative_linear(VG, ids, VDS,
                                        synth.L4, synth.W4, synth.CI)
    terminal_i.set_data(VG, current)
    mu2_line.set_data(VG, mu2)
    slope = np.gradient(current, VG)[ANCHOR]
    x0, y0 = VG[ANCHOR], current[ANCHOR]
    tx = np.array([x0 - 16, x0 + 16])
    tangent.set_data(tx, y0 + slope * (tx - x0))
    anchor_i.set_data([x0], [y0])
    anchor_mu.set_data([x0], [mu2[ANCHOR]])

    ideal_i.set_visible(stage >= 3)
    true_mu.set_visible(stage >= 3)
    tangent.set_visible(stage >= 2)
    anchor_i.set_visible(stage >= 2)
    mu2_line.set_visible(stage >= 2)
    anchor_mu.set_visible(stage >= 2)
    placeholder.set_visible(stage == 1)
    scale_box.set_visible(stage == 3)
    probe_note.set_visible(stage == 4)
    mu4_line.set_visible(stage == 4)
    if stage == 4:
        count = max(1, int(round(reveal * len(VG4))))
        mu4_line.set_data(VG4[:count], MU4[:count])
        probe_note.set_text("same $I_D$ + internal voltages\n"
                            "$V_{P1}$ and $V_{P2}$")
    else:
        mu4_line.set_data([], [])

    titles = {
        1: "Start with one gate sweep: measure $I_D$ versus $V_G$",
        2: "The local slope gives the two-probe mobility",
        3: "Increasing contact resistance changes the 2P answer",
        4: "Add $V_{P1}$ and $V_{P2}$: 4PP excludes the contact drop",
    }
    notes = {
        1: "This is the experimental input. No mobility has been calculated yet.",
        2: rf"At $V_G=+40$ V: $|g_m|={abs(slope)*1000:.1f}$ nA/V  →  "
           rf"$\mu_{{2P}}={mu2[ANCHOR]:.2f}$ cm$^2$/(V s)",
        3: "Same device geometry and model mobility; only $R_C$ is increasing.",
        4: "The green 4PP points return to the model input, while the red 2P curve remains distorted.",
    }
    colors = {1: BLUE, 2: ORANGE, 3: RED, 4: GREEN}
    stage_text.set_text(titles[stage])
    stage_text.set_color(colors[stage])
    takeaway.set_text(notes[stage])
    for index, text in enumerate(step_texts, start=1):
        text.set_color(colors[stage] if index == stage else "#b5bec4")
        text.set_weight("bold" if index == stage else "normal")
    if stage == 1:
        value_box.set_text("")
    elif stage in (2, 3):
        value_box.set_text(rf"at $+40$ V:  $\mu_{{2P}}={mu2[ANCHOR]:.2f}$"
                           "\n" + r"cm$^2$ V$^{-1}$ s$^{-1}$")
    else:
        value_box.set_text(rf"at $+40$ V:  2P = {mu2[ANCHOR]:.2f}   |   "
                           rf"4PP = {mu4[ANCHOR]:.2f}"
                           "\n" + r"cm$^2$ V$^{-1}$ s$^{-1}$")
    scale_box.set_text(rf"contact resistance: {scale:.2f} × model value")

    if stage != last_legend_stage:
        if stage == 1:
            ax_i.legend(handles=[terminal_i], loc="upper right")
            ax_mu.legend_ = None
        elif stage == 2:
            ax_i.legend(handles=[terminal_i, tangent], loc="upper right")
            ax_mu.legend(handles=[mu2_line], loc="upper left")
        elif stage == 3:
            ax_i.legend(handles=[ideal_i, terminal_i], loc="upper right")
            ax_mu.legend(handles=[true_mu, mu2_line], loc="upper left")
        else:
            ax_i.legend(handles=[ideal_i, terminal_i], loc="upper right")
            ax_mu.legend(handles=[true_mu, mu2_line, mu4_line],
                         loc="upper left")
        last_legend_stage = stage
    return (terminal_i, tangent, anchor_i, mu2_line, anchor_mu, mu4_line,
            stage_text, takeaway, value_box, scale_box, probe_note)


frame((4, MAX_SCALE, 1.0))
fig.savefig(OUT / "anim_rc_sweep_poster.png", dpi=600)
fig.savefig(OUT / "anim_rc_sweep_poster.pdf")
fig.savefig(OUT / "anim_rc_sweep_poster.svg")
GIF_DPI = 1000 / fig.get_size_inches()[0]
anim = FuncAnimation(fig, frame, frames=frames, interval=1000 / 12,
                     blit=False)
anim.save(OUT / "anim_rc_sweep.gif", writer=PillowWriter(fps=12), dpi=GIF_DPI)
plt.close(fig)
print("saved", OUT / "anim_rc_sweep.gif")
