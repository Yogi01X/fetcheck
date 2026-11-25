"""Generate the README illustration for fetcheck (SYNTHETIC device data).

Nature-style two-panel figure:
  (a) what contact resistance does to a reported mobility;
  (b) how fetcheck recovers the truth (4PP Hofstein + reliability factor).

Rerun: python examples/make_readme_fig.py
Output: docs/figures/fig_mobility_distortion.png
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fetcheck import mobility, reliability, synth  # noqa: E402

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "font.size": 8.5,
    "axes.labelsize": 9,
    "axes.linewidth": 0.8,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.major.size": 3.0,
    "ytick.major.size": 3.0,
    "legend.fontsize": 7.0,
    "legend.frameon": False,
    "lines.linewidth": 1.5,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "savefig.dpi": 600,
    "savefig.bbox": "tight",
    "mathtext.default": "regular",
})

RED, BLUE, GREEN, ORANGE, GRAY = ("#E64B35", "#3C5488", "#00A087",
                                  "#F39B7F", "#7A7A7A")
OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def save_svg(fig, path):
    """Write an editable SVG with stable LF endings and no trailing spaces."""
    fig.savefig(path)
    cleaned = "\n".join(line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(cleaned)

VG = np.arange(110.0, -41.0, -2.0)
ids4, vp1, vp2, ov = synth.transfer_4pp(VG, -3.0)
_, mu_hof = mobility.hofstein_4pp(VG, ids4, vp1, vp2, synth.VTH,
                                  synth.D4P, synth.W4, synth.CI)

fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0))
fig.subplots_adjust(wspace=0.30, left=0.08, right=0.99, top=0.91, bottom=0.18)

# ---------------- (a) distortion ----------------
a = ax[0]
a.plot(VG, synth.mu_true(ov), color="k", lw=1.8, label="true $\\mu(V_G)$ (input)")
for vds, c in [(-0.5, RED), (-3.0, BLUE), (-18.0, GREEN)]:
    ids2, _ = synth.transfer_2p(VG, vds)
    _, mu2 = mobility.derivative_linear(VG, ids2, vds,
                                        synth.L2, synth.W2, synth.CI)
    a.plot(VG, mu2, color=c, lw=1.1,
           label="2P derivative, $V_{DS}$ = %.1f V" % vds)
a.annotate("underestimated\n(contact voltage drop)",
           xy=(-25, 3.4), xytext=(0.055, 0.09), textcoords="axes fraction",
           fontsize=7.2, color="#a84020", ha="left", va="bottom",
           bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.92),
           arrowprops=dict(arrowstyle="-", color=RED, lw=0.7,
                           connectionstyle="arc3,rad=-0.12"))
a.annotate("threshold hump\n($\\partial R_C/\\partial V_G$)",
           xy=(12, 4.9), xytext=(0.055, 0.86), textcoords="axes fraction",
           fontsize=7.2, color=BLUE, ha="left", va="top",
           bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="none", alpha=0.92),
           arrowprops=dict(arrowstyle="-", color=BLUE, lw=0.7,
                           connectionstyle="arc3,rad=0.18"))
a.text(-0.13, 1.04, "(a)", transform=a.transAxes, fontsize=10, weight="bold")
a.set_xlim(-45, 85)
a.set_ylim(0, 12)
a.set_xlabel("$V_G$ (V)")
a.set_ylabel("apparent $\\mu$ (cm$^2$ V$^{-1}$ s$^{-1}$)")
a.legend(loc="upper right", handlelength=1.6)

# ---------------- (b) recovery ----------------
a = ax[1]
a.plot(VG, synth.mu_true(ov), color="k", lw=1.8, label="true $\\mu(V_G)$ (input)")
ids2, _ = synth.transfer_2p(VG, -3.0)
_, mu2 = mobility.derivative_linear(VG, ids2, -3.0,
                                    synth.L2, synth.W2, synth.CI)
a.plot(VG, mu2, color=GRAY, lw=1.0, alpha=0.85,
       label="2P derivative (apparent)")
a.plot(VG, mu_hof, "o", color="#007560", ms=2.8, mec="none",
       label="4PP Hofstein (Eq. 8)")
with np.errstate(divide="ignore", invalid="ignore"):
    g4 = np.where(np.abs(vp1 - vp2) > 0, np.abs(ids4 / (vp1 - vp2)), 0.0)
    g2 = np.where(np.abs(ids2) > 0, np.abs(ids2 / -3.0), 0.0)
fit4 = mobility.fit_linear_regime(VG, g4, 1.0, synth.D4P, synth.W4,
                                  synth.CI, (-40.0, 80.0))
fit2 = mobility.fit_linear_regime(VG, g2, 1.0, synth.L2, synth.W2,
                                  synth.CI, (-40.0, 60.0))
r4 = reliability.reliability_factor(VG, g4, fit4["slope"], (-40.0, 80.0))
r2 = reliability.reliability_factor(VG, g2, fit2["slope"], (-40.0, 60.0))
a.text(0.04, 0.07,
       "reliability factor\n$r_{4PP}$ = %.2f   $r_{2P}$ = %.2f" % (r4, r2),
       transform=a.transAxes, fontsize=7.6, ha="left",
       bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="0.75", lw=0.6))
a.text(-0.13, 1.04, "(b)", transform=a.transAxes, fontsize=10, weight="bold")
a.set_xlim(-45, 85)
a.set_ylim(0, 12)
a.set_xlabel("$V_G$ (V)")
a.set_ylabel("$\\mu$ (cm$^2$ V$^{-1}$ s$^{-1}$)")
a.legend(loc="upper right", handlelength=1.6)

fig.savefig(OUT / "fig_mobility_distortion.png", dpi=600)
save_svg(fig, OUT / "fig_mobility_distortion.svg")
fig.savefig(OUT / "fig_mobility_distortion.pdf")
plt.close(fig)
print("saved", OUT / "fig_mobility_distortion.png")
