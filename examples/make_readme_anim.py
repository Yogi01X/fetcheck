"""Generate the fetcheck README animation (GIF).

Synthetic GCA device (fetcheck.synth, truth known by construction): the
contact resistance is swept from nearly zero to twice the paper-like value
and the apparent 2P derivative mobility degrades progressively — the
disease the package screens for, shown as a continuous sweep.

Rerun: python examples/make_readme_anim.py   (needs pillow)
Output: docs/figures/anim_rc_sweep.gif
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
    "font.size": 9,
    "axes.labelsize": 9,
    "axes.linewidth": 0.8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 7.5,
    "legend.frameon": False,
    "mathtext.default": "regular",
})

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

VG = np.arange(110.0, -41.0, -2.0)
OV = np.maximum(synth.VTH - VG, 0.0)
MU_TRUE = synth.mu_true(OV)
VDS = -3.0


def transfer_2p_scaled(vg, vds, scale):
    """2P transfer with R_C(V_G) scaled by `scale` (everything else fixed)."""
    ov = np.maximum(synth.VTH - np.asarray(vg, dtype=float), 0.0)
    rc = scale * synth.rc_w_true(ov) / synth.W2
    j = synth.gca_j(ov, abs(vds), synth.L2, synth.W2,
                    synth.SRC_FRAC * rc, (1 - synth.SRC_FRAC) * rc)
    return -j


fig, ax = plt.subplots(figsize=(4.7, 3.0))
fig.subplots_adjust(left=0.14, right=0.97, top=0.93, bottom=0.15)
ax.plot(VG, MU_TRUE, color="k", lw=1.8, label="true $\\mu(V_G)$")
(line,) = ax.plot([], [], color="#E64B35", lw=1.5,
                  label="2P derivative (apparent)")
ax.set_xlim(-45, 85)
ax.set_ylim(0, 12)
ax.set_xlabel("$V_G$ (V)")
ax.set_ylabel("apparent $\\mu$ (cm$^2$ V$^{-1}$ s$^{-1}$)")
ax.legend(loc="upper right", handlelength=1.6)
txt = ax.text(0.035, 0.055, "", transform=ax.transAxes, fontsize=8.5,
              bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="0.7",
                        lw=0.6))
scales = np.geomspace(0.02, 2.0, 50)


def frame(s):
    ids = transfer_2p_scaled(VG, VDS, s)
    _, mu2 = mobility.derivative_linear(VG, ids, VDS,
                                        synth.L2, synth.W2, synth.CI)
    line.set_data(VG, mu2)
    on = s * synth.rc_w_true(40.0)          # on-state RC*W [ohm cm]
    txt.set_text("$R_C\\,W$ $\\times$ %.2f  (on-state %.0f $\\Omega\\,$cm)"
                 % (s, on))
    return line, txt


anim = FuncAnimation(fig, frame, frames=scales, interval=90, blit=True)
anim.save(OUT / "anim_rc_sweep.gif", writer=PillowWriter(fps=11))
print("saved", OUT / "anim_rc_sweep.gif")
