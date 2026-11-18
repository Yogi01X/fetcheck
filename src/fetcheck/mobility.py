"""Mobility extraction methods for FET transfer characteristics.

Equation numbers refer to Zhang et al. 2025 (main text and SI).

Conventions
-----------
* Geometry (L, W, D4P) in cm, Ci in F/cm^2, mobility in cm^2/(V s).
* Functions accept signed measured arrays; magnitudes are used where the
  paper's equations carry |.| notation. Sweep branches must be split by
  the caller BEFORE calling (no implicit cycle handling).
* Derivatives use actual (possibly non-uniform) gate-voltage spacing via
  numpy.gradient; no smoothing is applied implicitly.
* 2P results are APPARENT mobilities: they are biased whenever contact
  resistance or a mu-VG dependence is present (paper Eqs. 3-5).
"""

from __future__ import annotations

import numpy as np


def _check_1d(name, arr):
    arr = np.asarray(arr, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be a 1-D array (split sweep branches first)")
    return arr


def derivative_linear(vg, ids, vds, L, W, Ci):
    """Eq. 1: 2P linear-regime derivative mobility (APPARENT).

    mu = L / (W * Ci * |VDS|) * |dIDS/dVG|

    Valid only if mu is VG-independent and contact resistance negligible.
    Returns (vg, mu) on the input grid.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    gm = np.gradient(ids, vg)
    mu = L / (W * Ci) * np.abs(gm) / abs(vds)
    return vg, mu


def derivative_saturation(vg, ids, L, W, Ci):
    """Eq. 2: 2P saturation-regime derivative mobility (APPARENT).

    mu = 2L / (W * Ci) * (d sqrt(|IDS|) / dVG)^2

    Inherently unreliable for VG-dependent mobility: charge distribution
    is non-uniform along the channel in saturation (paper, Sec. 2.4).
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    root = np.sqrt(np.abs(ids))
    slope = np.gradient(root, vg)
    mu = 2.0 * L / (W * Ci) * slope**2
    return vg, mu


def derivative_4pp(vg, ids, v4p, D4P, W, Ci):
    """Eq. 6: 4PP derivative mobility from conductance G4PP = IDS/V4P.

    mu = D4P / (W * Ci) * |d(IDS/V4P)/dVG|

    Linear regime only; inaccurate when mu depends on VG (SI Sec. 4).
    """
    vg, ids, v4p = (_check_1d(n, a) for n, a in (("vg", vg), ("ids", ids), ("v4p", v4p)))
    with np.errstate(divide="ignore", invalid="ignore"):
        g4pp = np.where(np.abs(v4p) > 0, ids / v4p, np.nan)
    slope = np.gradient(g4pp, vg)
    mu = D4P / (W * Ci) * np.abs(slope)
    return vg, mu


def hofstein_4pp(vg, ids, vp1, vp2, vth, D4P, W, Ci, min_overdrive=5.0):
    """Eq. 8 / SI Eq. S2: Hofstein-Heiman integral mobility for 4PP.

    mu = D4P / (W*Ci) * |IDS| /
         (|VG-Vth|*|VP1-VP2| - 0.5*|VP1^2 - VP2^2|)

    Rigorous for VG-dependent mobility (no differentiation); requires the
    threshold voltage vth (paper uses the turn-on voltage). Points with
    |VG-Vth| < min_overdrive or a non-positive denominator are masked to
    NaN (division becomes singular near threshold).
    """
    vg, ids, vp1, vp2 = (_check_1d(n, a) for n, a in
                         (("vg", vg), ("ids", ids), ("vp1", vp1), ("vp2", vp2)))
    overdrive = np.abs(vg - vth)
    denom = overdrive * np.abs(vp1 - vp2) - 0.5 * np.abs(vp1**2 - vp2**2)
    with np.errstate(divide="ignore", invalid="ignore"):
        mu = D4P / (W * Ci) * np.abs(ids) / denom
    invalid = (overdrive < min_overdrive) | ~np.isfinite(mu) | (denom <= 0)
    mu = np.where(invalid, np.nan, mu)
    return vg, mu


def hofstein_2p(vg, ids, vds, vth, rc_source, rc_drain, L, W, Ci, min_overdrive=5.0):
    """Eq. 7: Hofstein method for 2P with known contact resistances.

    VD' = VDS - IDS*RC,Drain ; VS' = IDS*RC,Source (signed, p-type
    convention of the paper). rc_source / rc_drain may be scalars or
    arrays on the vg grid.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    vd = vds - ids * np.asarray(rc_drain)
    vs = ids * np.asarray(rc_source)
    overdrive = np.abs(vg - vth)
    denom = overdrive * np.abs(vd - vs) - 0.5 * np.abs(vd**2 - vs**2)
    with np.errstate(divide="ignore", invalid="ignore"):
        mu = L / (W * Ci) * np.abs(ids) / denom
    invalid = (overdrive < min_overdrive) | ~np.isfinite(mu) | (denom <= 0)
    mu = np.where(invalid, np.nan, mu)
    return vg, mu


def fit_linear_regime(vg, ids, vds, L, W, Ci, fit_range):
    """Least-squares mobility from the linear-regime transfer slope.

    Fits IDS vs VG within fit_range=(vg_lo, vg_hi); slope -> transconductance:
        mu_fit = L / (W * Ci * |VDS|) * |slope|
    Returns dict(mu, slope, intercept, r2, vth_x, n, fit_range) where
    vth_x is the x-axis intercept of the fit line.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    m = (vg >= min(fit_range)) & (vg <= max(fit_range))
    if m.sum() < 3:
        raise ValueError("fit_range contains fewer than 3 points")
    slope, intercept = np.polyfit(vg[m], ids[m], 1)
    resid = ids[m] - (slope * vg[m] + intercept)
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((ids[m] - ids[m].mean())**2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
    mu = L / (W * Ci) * abs(slope) / abs(vds)
    return dict(mu=mu, slope=slope, intercept=intercept, r2=r2,
                vth_x=-intercept / slope if slope != 0 else np.nan,
                n=int(m.sum()), fit_range=tuple(fit_range),
                ss_res=ss_res)


def fit_saturation_regime(vg, ids, L, W, Ci, fit_range):
    """Least-squares saturation mobility from sqrt(|IDS|) vs VG (Eq. 2 basis).

    mu_fit = 2L / (W * Ci) * slope^2 ; vth_x from the intercept.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    root = np.sqrt(np.abs(ids))
    m = (vg >= min(fit_range)) & (vg <= max(fit_range))
    if m.sum() < 3:
        raise ValueError("fit_range contains fewer than 3 points")
    slope, intercept = np.polyfit(vg[m], root[m], 1)
    resid = root[m] - (slope * vg[m] + intercept)
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((root[m] - root[m].mean())**2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
    mu = 2.0 * L / (W * Ci) * slope**2
    return dict(mu=mu, slope=slope, intercept=intercept, r2=r2,
                vth_x=-intercept / slope if slope != 0 else np.nan,
                n=int(m.sum()), fit_range=tuple(fit_range),
                ss_res=ss_res)
