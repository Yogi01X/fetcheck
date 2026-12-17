"""Reliability diagnostics for FET data (Zhang et al. 2025 framework).

Each check returns a dict with at least:
    id       check identifier (R1-R7)
    flag     'OK' | 'NOTE' | 'WARN' | 'FAIL'      (NOTE = information
             missing, aligned with the q1d_hall flag vocabulary)
    detail   human-readable evidence string
    value    headline numeric value (or None)

Checks R1-R5 run on 2P literature data alone; R6 audits reporting
completeness; R7 needs 4PP probe voltages.

Record-level verdicts (PASS / CAUTION / UNRELIABLE / INSUFFICIENT DATA) are
assigned by summarise(): the worst check flag maps to FAIL -> UNRELIABLE,
WARN -> CAUTION, OK-only -> PASS, NOTE-only -> INSUFFICIENT DATA.
"""

from __future__ import annotations

import numpy as np

# ---- applicability criteria ------------------------------------------------

DEEP_LINEAR_TOL = 0.05   # |VDS|/|VG-Vth| < 5 % (paper Sec. 2.6)
PINCHOFF_FIELD = 20.0    # V/mm, onset of channel pinch-off in the paper
R_RELIABLE = 0.8         # reliability-factor threshold (Choi et al. 2018)


def check_deep_linear(vg, vds, vth, tol=DEEP_LINEAR_TOL):
    """Boolean mask of points satisfying |VDS|/|VG-Vth| < tol."""
    vg = np.asarray(vg, dtype=float)
    overdrive = np.abs(vg - vth)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.abs(vds) / overdrive
    return ratio < tol


def check_pinchoff(vds_values, vp1_saturation):
    """R7: flag 4PP data where the drain-side probe saturates.

    vp1_saturation: bool or array of bool per VDS (True = VP1 clamped,
    i.e. channel pinched off -> 4PP extraction invalid, paper Fig. S4).
    """
    sat = np.atleast_1d(np.asarray(vp1_saturation, dtype=bool))
    vds_values = np.atleast_1d(np.asarray(vds_values, dtype=float))
    bad = vds_values[sat]
    if bad.size:
        return dict(id="R7", flag="FAIL",
                    value=float(np.min(np.abs(bad))),
                    detail=f"VP1 saturates from |VDS| = {np.min(np.abs(bad))} V "
                           f"-> 4PP invalid above this bias (pinch-off)")
    return dict(id="R7", flag="OK", value=None,
                detail="no probe saturation detected in the measured window")


def check_field_window(vds_over_l_values, limit=PINCHOFF_FIELD):
    """Field-strength window check: |VDS|/L [V/mm] vs pinch-off limit."""
    f = np.asarray(vds_over_l_values, dtype=float)
    if np.any(np.abs(f) >= limit):
        return dict(id="R7b", flag="WARN", value=float(np.max(np.abs(f))),
                    detail=f"max |VDS|/L = {np.max(np.abs(f)):.1f} V/mm exceeds "
                           f"the {limit} V/mm pinch-off onset of the reference study")
    return dict(id="R7b", flag="OK", value=float(np.max(np.abs(f))),
                detail=f"max |VDS|/L = {np.max(np.abs(f)):.1f} V/mm within linear window")


# ---- literature screening checks (2P data only) ----------------------------

def r1_reliability_factor(r):
    """R1: reliability factor (Choi 2018) threshold."""
    if r is None or not np.isfinite(r):
        return dict(id="R1", flag="NOTE", value=None,
                    detail="reliability factor not computed")
    # A fit at the exact cutoff can land on either side across BLAS builds.
    # Keep the measured value unchanged and send numerical ties to review.
    margin = 32 * np.spacing(R_RELIABLE)
    flag = "OK" if r > R_RELIABLE + margin else ("WARN" if r >= 0.5 else "FAIL")
    return dict(id="R1", flag=flag, value=float(r),
                detail=f"r = {r:.2f} (threshold {R_RELIABLE}, numerical ties require review); "
                       f"mu_eff = r * mu_fit")


def r2_lin_sat_consistency(mu_lin, mu_sat):
    """R2: saturation mobility should not exceed linear mobility."""
    if mu_lin is None or mu_sat is None:
        return dict(id="R2", flag="NOTE", value=None,
                    detail="need both mu_lin and mu_sat")
    if not np.isfinite(mu_lin) or not np.isfinite(mu_sat) or mu_lin <= 0 or mu_sat <= 0:
        return dict(id="R2", flag="NOTE", value=None, detail="need positive finite mobilities")
    ratio = mu_sat / mu_lin
    spread = max(ratio, 1.0 / ratio)
    flag = "OK" if spread <= 1.2 else ("WARN" if spread <= 2.0 else "FAIL")
    return dict(id="R2", flag=flag, value=float(ratio),
                detail=f"mu_sat/mu_lin = {ratio:.2f}; >1 suggests "
                       f"dRC/dVG-driven overestimation in saturation")


def r3_vds_dependence(fields_v_per_mm, mus):
    """R3: apparent mobility should be independent of |VDS|/L.

    Fits mu vs field; a positive trend beyond `tol` relative variation
    flags contact-resistance / pinch-off distortion (paper Fig. 5).
    """
    f = np.asarray(fields_v_per_mm, dtype=float)
    m = np.asarray(mus, dtype=float)
    ok = np.isfinite(f) & np.isfinite(m)
    if ok.sum() < 3:
        return dict(id="R3", flag="NOTE", value=None,
                    detail="need mu at >=3 field strengths")
    slope, intercept = np.polyfit(np.abs(f[ok]), m[ok], 1)
    span = np.ptp(np.abs(f[ok]))
    rel_change = abs(slope) * span / abs(intercept) if intercept else np.inf
    flag = "OK" if rel_change <= 0.1 else ("WARN" if rel_change <= 0.3 else "FAIL")
    return dict(id="R3", flag=flag, value=float(rel_change),
                detail=f"relative mu change over {span:.1f} V/mm: "
                       f"{100*rel_change:.0f} %")


def r4_geometry_risk(L, W, mu_reported, mu_benchmark=5.0):
    """R4: small L/W plus high reported mobility -> RC-dominated risk."""
    if L is None or W is None:
        return dict(id="R4", flag="NOTE", value=None,
                    detail="channel geometry not reported")
    lw = L / W
    risk = (lw < 0.5)
    flag = "WARN" if risk else "OK"
    return dict(id="R4", flag=flag, value=float(lw),
                detail=f"L/W = {lw:.2f}; L/W < 0.5 makes RS comparable to RC "
                       f"(paper: 2P device L/W = 0.1, 4PP L/W = 5)")


def r5_mobility_hump(vg, mu, vth, window=20.0):
    """R5: hump of apparent mu near threshold -> large dRC/dVG.

    Compares max |mu| within +/-`window` V of vth against the median in
    accumulation; a pronounced near-threshold peak flags the derivative
    term of Eq. 5 (paper Figs. 4e, S7).
    """
    vg = np.asarray(vg, dtype=float)
    mu = np.asarray(mu, dtype=float)
    near = np.abs(vg - vth) <= window
    far = (np.abs(vg - vth) > 2 * window) & np.isfinite(mu)
    if near.sum() < 2 or far.sum() < 3:
        return dict(id="R5", flag="NOTE", value=None,
                    detail="insufficient points around threshold")
    if np.sum(near & np.isfinite(mu)) < 2:
        return dict(id="R5", flag="NOTE", value=None, detail="insufficient finite near-threshold points")
    peak = np.nanmax(np.abs(mu[near & np.isfinite(mu)]))
    base = np.nanmedian(np.abs(mu[far]))
    ratio = peak / base if base > 0 else np.inf
    flag = "OK" if ratio <= 1.3 else ("WARN" if ratio <= 2.0 else "FAIL")
    return dict(id="R5", flag=flag, value=float(ratio),
                detail=f"near-threshold mu peak / accumulation median = {ratio:.2f}")


def r6_reporting_completeness(meta: dict):
    """R6: audit required reporting fields of a literature dataset.

    meta keys checked: L, W, Ci, vds, scan_rate, temperature,
    hysteresis_direction, regime. Missing entries are listed.
    """
    required = ["L", "W", "Ci", "vds", "scan_rate", "temperature",
                "hysteresis_direction", "regime"]
    missing = [k for k in required if meta.get(k) in (None, "", "unknown")]
    flag = "OK" if not missing else "NOTE"
    return dict(id="R6", flag=flag, value=len(missing),
                detail=("missing: " + ", ".join(missing)) if missing
                else "all key measurement conditions reported")


def summarise(checks):
    """Aggregate check dicts into an overall record-level verdict."""
    order = {"FAIL": 3, "WARN": 2, "OK": 1, "NOTE": 0}
    worst = max((order.get(c["flag"], 0) for c in checks), default=0)
    verdict = {3: "UNRELIABLE", 2: "CAUTION", 1: "PASS", 0: "INSUFFICIENT DATA"}[worst]
    if worst == 1 and any(c["flag"] == "NOTE" for c in checks):
        verdict = "CAUTION"
    return dict(verdict=verdict,
                n_fail=sum(c["flag"] == "FAIL" for c in checks),
                n_warn=sum(c["flag"] == "WARN" for c in checks),
                checks=checks)
