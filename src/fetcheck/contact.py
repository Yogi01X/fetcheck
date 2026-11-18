"""Contact and channel sheet resistance extraction from 4PP output
characteristics (Zhang et al. 2025, Eqs. 9-10).

    RS = (dV4P/dIDS) * (L / D4P)          channel resistance
    RC = dVDS/dIDS - (dV4P/dIDS)*(L/D4P)  contact resistance (Rtot - RS)

Validity: deeply linear regime, |VDS|/|VG-Vth| < 5 % criterion of the
paper (see diagnostics.check_deep_linear). R*W products are reported for
geometry-independent comparison; on one chip RC*W and RS*W/L are
device-independent, enabling 2P-equivalent conversion.
"""

from __future__ import annotations

import numpy as np


def extract_resistances(vds, ids, v4p, L, D4P, fit_window=None):
    """Extract Rtot, RS, RC from one output sweep at fixed VG.

    Parameters
    ----------
    vds, ids, v4p : array-like   output sweep (drain voltage, channel
                                 current, four-probe voltage)
    L, D4P : float               channel length and probe distance (cm)
    fit_window : (i_lo, i_hi) or None
                                 current window [A] for the linear fit;
                                 None uses the full sweep.

    Returns dict with rtot, rs, rc [ohm], the fit slopes, R^2 of both
    fits, and the number of points used.
    """
    vds = np.asarray(vds, dtype=float)
    ids = np.asarray(ids, dtype=float)
    v4p = np.asarray(v4p, dtype=float)
    if fit_window is not None:
        lo, hi = sorted(fit_window)
        m = (np.abs(ids) >= lo) & (np.abs(ids) <= hi)
    else:
        m = np.ones_like(ids, dtype=bool)
    if m.sum() < 3:
        raise ValueError("fewer than 3 points in fit window")

    def _vslope(y):
        slope, intercept = np.polyfit(ids[m], y[m], 1)
        resid = y[m] - (slope * ids[m] + intercept)
        ss_res = float(np.sum(resid**2))
        ss_tot = float(np.sum((y[m] - y[m].mean())**2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
        return slope, intercept, r2

    s_tot, _, r2_tot = _vslope(vds)
    s_4p, _, r2_4p = _vslope(v4p)
    rs = s_4p * (L / D4P)
    return dict(rtot=s_tot, rs=rs, rc=s_tot - rs,
                slope_tot=s_tot, slope_4p=s_4p,
                r2_tot=r2_tot, r2_4p=r2_4p, n=int(m.sum()))


def convert_geometry(rc_w, rs_w, L_from, L_to):
    """Convert RC*W and RS*W between devices on one chip (SI Sec. 10).

    RC*W is geometry-independent; RS*W scales with L:
        RS,to*W = (L_to / L_from) * RS,from*W
    Returns (rc_w_to, rs_w_to) -- rc_w_to equals rc_w by construction.
    """
    return rc_w, rs_w * (L_to / L_from)


def rc_over_rs_ratio(rc_w, rs_w, L_to, L_from):
    """RC/RS of the equivalent device of length L_to (same chip).

    RC*W invariant, RS*W scales with L_to/L_from, so
        RC_to/RS_to = (RC_from/RS_from) * (L_from/L_to).
    """
    return (rc_w / rs_w) * (L_from / L_to)
