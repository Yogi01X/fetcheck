"""Digitize a published transfer curve and run it through fetcheck
(Round 5 of the literature trial: digitize-then-check).

Target: Steffens et al. 2025, ACS Appl. Mater. Interfaces (DOI 10.1021/acsami.5c17364),
Fig. 3 top-right panel — PhC2-BQQDI bottom-contact TFT with MeSTP-functionalized
contacts, L = 80 um, W = 200 um, V_DS = 0.1 V. The article reports
mu_eff,lin = 0.9 cm2/Vs (intrinsic mu0 = 1.1, RC*W = 130 Ohm cm).

Run from the repository root: python examples/digitize_steffens_fig3.py
Outputs under docs/literature_trial/steffens_digitized/: extracted curve CSV,
extraction metadata, the fetcheck record/report, and a QA overlay figure.

All digitized values are estimates from a raster figure (733x512 source;
y ~26 px/decade, x ~69 px/V). Calibration anchors were read from the figure's
own tick positions, cross-checked against the readable bottom-row panel.
"""
from pathlib import Path
import csv
import json
import sys
import urllib.request
from collections import deque

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "literature_trial" / "steffens_digitized"
FIGURE_URL = "https://cdn.ncbi.nlm.nih.gov/pmc/blobs/7cea/12781057/1b43cdf7f00e/am5c17364_0003.jpg"
DOI = "10.1021/acsami.5c17364"
CI_F_CM2 = 0.6e-6

# calibration (panel-local pixel coords; the crop is x = 486..733, y = 0..260 of fig3.jpg)
X1_PX, X1_V = 36, -1.0
X2_PX, X2_V = 243, 2.0
Y1_PX, Y1_V = 22, 1e-5    # top decade
Y2_PX, Y2_V = 229, 1e-13  # bottom decade
INSET = (152, 87, 230, 165)      # inset box incl. borders (detected in the source image)
LEGEND_SWATCH = (70, 100)        # drop components with x<70 and mean y<100


def fetch_panel():
    """Download the figure and crop the top-right panel."""
    raw = Path(__file__).parent.parent / ".tmp_steffens_fig3.jpg"
    raw.parent.mkdir(exist_ok=True)
    if not raw.exists():
        with urllib.request.urlopen(FIGURE_URL, timeout=60) as resp:
            raw.write_bytes(resp.read())
    img = Image.open(raw).convert("RGB")
    W, H = img.size
    return img.crop((int(W * 2 / 3) - 2, 0, W, int(H / 2) + 4)), raw


def isolate_green(panel):
    arr = np.asarray(panel).astype(int)
    R, G, B = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mask = (G - R > 12) & (G - B > 12)
    mask[:Y1_PX, :] = False
    mask[Y2_PX:, :] = False
    mask[:, :X1_PX - 6] = False
    mask[:, X2_PX + 2:] = False
    mask[INSET[1]:INSET[3] + 1, INSET[0]:INSET[2] + 1] = False
    visited = np.zeros_like(mask, dtype=bool)
    components = []
    for y in range(mask.shape[0]):
        for x in range(mask.shape[1]):
            if not mask[y, x] or visited[y, x]:
                continue
            q = deque([(x, y)])
            visited[y, x] = True
            comp = []
            while q:
                cx, cy = q.popleft()
                comp.append((cx, cy))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nx, ny = cx + dx, cy + dy
                        if (0 <= nx < mask.shape[1] and 0 <= ny < mask.shape[0]
                                and mask[ny, nx] and not visited[ny, nx]):
                            visited[ny, nx] = True
                            q.append((nx, ny))
            if len(comp) >= 4:
                xs = [p[0] for p in comp]
                components.append((min(xs), max(xs), float(np.mean([p[1] for p in comp])), comp))
    kept = [c for c in components if not (c[1] < LEGEND_SWATCH[0] and c[2] < LEGEND_SWATCH[1])]
    by_x = {}
    for c in kept:
        for x, y in c[3]:
            by_x.setdefault(x, []).append(y)
    rows = []
    for x in sorted(by_x):
        y = float(np.median(by_x[x]))
        vg = X1_V + (x - X1_PX) / (X2_PX - X1_PX) * (X2_V - X1_V)
        logi = np.log10(Y1_V) + (y - Y1_PX) / (Y2_PX - Y1_PX) * (np.log10(Y2_V) - np.log10(Y1_V))
        rows.append({"vg_V": round(vg, 4), "ids_A": float(10 ** logi), "pixel_x": x, "pixel_y": y})
    lg = np.log10(np.asarray([r["ids_A"] for r in rows]))
    if len(lg) > 9:
        filt = lg.copy()
        for i in range(2, len(lg) - 2):
            filt[i] = np.median(lg[i - 2:i + 3])
        rows = [dict(r, ids_A=float(10 ** v)) for r, v in zip(rows, filt)]
    return rows, components


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    panel, raw_path = fetch_panel()
    rows, components = isolate_green(panel)
    vg = np.asarray([r["vg_V"] for r in rows])
    ids = np.asarray([r["ids_A"] for r in rows])
    print(f"digitized {len(rows)} points: VG {vg.min():.3f}..{vg.max():.3f} V, "
          f"I {ids.min():.3g}..{ids.max():.3g} A")

    (OUT / "extracted_curve.csv").write_text(
        "".join("vg_V,ids_A,pixel_x,pixel_y\n" +
                "".join(f"{r['vg_V']},{r['ids_A']:.6e},{r['pixel_x']},{r['pixel_y']}\n" for r in rows)),
        encoding="utf-8")
    metadata = {
        "figure": "Steffens et al. 2025, ACS Appl. Mater. Interfaces, DOI 10.1021/acsami.5c17364, "
                  "Fig. 3 top-right panel (PMC12781057)",
        "series": "PhC2-BQQDI bottom-contact, MeSTP, L=80 um, W=200 um, V_DS=0.1 V",
        "calibration": {"x": [[X1_PX, X1_V], [X2_PX, X2_V], "linear"],
                        "y": [[Y1_PX, Y1_V], [Y2_PX, Y2_V], "log10-linear"]},
        "isolation": "greenish mask (G-R>12, G-B>12), connected components, legend swatch and "
                     "inset excluded, one median y per x column, 5-point log-median filter",
        "notes": "Digitized estimates from a raster figure; y ~26 px/decade, x ~69 px/V. "
                 "Uncertainty: ~+/-0.04 decade in I, ~+/-0.03 V in VG.",
    }
    (OUT / "extraction_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    # ELR threshold on the top half of the ON branch
    g = ids / 0.1
    on = ids > 0.5 * ids.max()
    slope, intercept = np.polyfit(vg[on], g[on], 1)
    vth = float(-intercept / slope)
    print(f"ELR threshold = {vth:.3f} V (article: turn-on -0.2..-0.7 V)")

    sys.path.insert(0, str(HERE.parent / "src"))
    from fetcheck import assess_record
    record = {
        "schema_version": "0.2.0",
        "record_id": "steffens2025_phc2_bqqdi_mestp_si_digitized",
        "source": {
            "type": "digitized_curve",
            "doi": DOI,
            "location": "Steffens et al. 2025, ACS Appl. Mater. Interfaces, Fig. 3 top-right panel "
                        "(PhC2-BQQDI, bottom contact, MeSTP, L=80 um, W=200 um, V_DS=0.1 V)",
            "limitations": metadata["notes"] + " Reported values (mu_eff,lin = 0.9, mu0 = 1.1 cm2/Vs, "
                            "RC*W = 130 Ohm cm) from the article text.",
        },
        "device": {"geometry": {"channel_length_cm": 8.0e-3, "channel_width_cm": 0.02},
                   "gate_capacitance_F_cm2": CI_F_CM2},
        "measurement": {"technique": "fet_2p", "bias": {"drain_V": 0.1},
                        "regime": "linear", "temperature_K": 293.15},
        "reported": {"quantity": "mobility", "value_cm2_Vs": 0.9,
                     "method": "article: effective linear-regime mobility of the same device class"},
        "curves": {"transfer_lin": {"vg_V": vg.tolist(), "ids_A": ids.tolist(), "vds_V": 0.1}},
        "analysis_options": {
            "gca_valid": True, "carrier_type": "electron", "threshold_V": vth,
            "fit_range_V": [vth + 2.0, 1.9],
            "model_evidence": "BGTC n-channel accumulation FET; digitized transfer at V_DS=0.1 V.",
        },
    }
    report = assess_record(record)
    (OUT / "steffens2025_phc2_bqqdi_mestp_si_digitized.record.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8")
    (OUT / "steffens2025_phc2_bqqdi_mestp_si_digitized.report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8")
    print("verdict:", report.get("verdict"))
    print("extracted:", {k: round(v, 4) if isinstance(v, float) else v
                         for k, v in report.get("extracted", {}).items()
                         if not isinstance(v, (list, dict))})
    for c in report["checks"]:
        if c["flag"] in ("WARN", "FAIL"):
            print(f"  [{c['flag']}] {c['id']}: {c['detail']}")

    # QA overlay figure
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.5, 5.2))
    ax.imshow(np.asarray(panel), extent=[0, 247, 260, 0], aspect="auto")
    px = [r["pixel_x"] for r in rows]
    py = [r["pixel_y"] for r in rows]
    ax.plot(px, py, "o", ms=3, mfc="none", mec="#00D8FF", mew=1.0, label="digitized (MeSTP)")
    ax.axvspan(36 + (vth + 2.0 + 1.0) * 69 / 3, 243, color="#FFD700", alpha=0.12)
    ax.set_xlim(8, 245)
    ax.set_ylim(233, 0)
    ax.set_axis_off()
    ax.legend(loc="upper left", fontsize=7)
    fig.savefig(OUT / "qa_digitized_overlay.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # human-review comparison: original figure vs re-plotted extracted curve
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4),
                             gridspec_kw={"width_ratios": [1.06, 1.0]})
    left, right = axes
    left.imshow(np.asarray(panel), extent=[0, 247, 260, 0], aspect="auto")
    left.set_xlim(0, 247)
    left.set_ylim(244, 0)
    left.set_axis_off()
    left.set_title("(a) source figure (PhC$_2$-BQQDI, MeSTP)", fontsize=8)
    right.semilogy(vg, ids, color="#3C5488", lw=1.0)
    ov = vg - vth
    win = (ov > 2.0) & (vg <= 1.9)
    right.axvline(vth, color="k", lw=0.7, ls=":", label=f"ELR $V_{{th}}$={vth:.2f} V")
    right.axvspan(max(vth + 2.0, vg.min()), 1.9, color="#FFD700", alpha=0.12,
                  label="deep-linear fit window")
    right.set_xlim(-1.0, 2.0)
    right.set_ylim(1e-13, 1e-5)
    right.set_xlabel(r"$V_{GS}$ (V)", fontsize=8)
    right.set_ylabel(r"$|I_{DS}|$ (A)", fontsize=8)
    right.set_title("(b) re-plotted digitized curve", fontsize=8)
    right.tick_params(labelsize=7)
    right.legend(loc="upper left", fontsize=6.5, frameon=False)
    for spine in right.spines.values():
        spine.set_linewidth(0.8)
    fig.tight_layout()
    fig.savefig(OUT / "qa_comparison.png", dpi=300)
    plt.close(fig)
    print("outputs under", OUT)


if __name__ == "__main__":
    main()
