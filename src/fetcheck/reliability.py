"""Reliability factor and effective mobility (Choi et al., Nat. Mater. 2018,
17, 2), in the reference-point-shifted form used by Zhang et al. 2025 (SI Sec. 3).

The reliability factor compares the average conductance swing over the
claimed operating window with the fitted transconductance (maximum slope):

    r = | [G(v_hi) - G(v_lo)] / (v_hi - v_lo) | / |slope_fit|

    mu_eff = r * mu_fit

r < ~0.8 indicates non-ideal transfer characteristics (contact resistance,
trap filling, bias stress, ...), i.e. the fitted mobility overstates the
device-relevant value.
"""

from __future__ import annotations

import numpy as np


def reliability_factor(vg, conductance, slope_fit, v_refs):
    """Reliability factor from a conductance curve and a fitted slope.

    Parameters
    ----------
    vg : array-like          gate voltages (any sweep order)
    conductance : array-like G = IDS/VDS (2P) or G4PP = IDS/V4P (4PP),
                             signed; magnitudes are used.
    slope_fit : float        fitted dG/dVG from the least-squares mobility fit
    v_refs : (v_lo, v_hi)    reference voltages bounding the operating window
                             (paper: (-40, +60) for 2P, (-40, +80) for 4PP,
                             replacing Choi's VG=0 reference because of the
                             large positive turn-on voltage)
    """
    vg = np.asarray(vg, dtype=float)
    g = np.abs(np.asarray(conductance, dtype=float))
    order = np.argsort(vg)
    v_lo, v_hi = min(v_refs), max(v_refs)
    if v_lo < vg[order[0]] or v_hi > vg[order[-1]]:
        raise ValueError("v_refs outside the measured VG range")
    g_lo = np.interp(v_lo, vg[order], g[order])
    g_hi = np.interp(v_hi, vg[order], g[order])
    avg_slope = abs((g_hi - g_lo) / (v_hi - v_lo))
    if slope_fit == 0:
        return np.nan
    return avg_slope / abs(slope_fit)


def effective_mobility(mu_fit, r):
    """Effective mobility: mu_eff = r * mu_fit (Choi et al. 2018)."""
    return r * mu_fit
