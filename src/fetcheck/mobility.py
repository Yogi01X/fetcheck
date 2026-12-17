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

import warnings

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


def hofstein_4pp(vg, ids, vp1, vp2, vth, D4P, W, Ci, min_overdrive=5.0,
                 min_probe_delta=1.0e-6, current_sign=None):
    """Eq. 8 / SI Eq. S2: Hofstein-Heiman integral mobility for 4PP.

    mu = D4P / (W*Ci) * |IDS| /
         (|VG-Vth|*|VP1-VP2| - 0.5*|VP1^2 - VP2^2|)

    Rigorous for VG-dependent mobility (no differentiation); requires the
    threshold voltage vth (paper uses the turn-on voltage). Points with
    |VG-Vth| < min_overdrive or a non-positive denominator are masked to
    NaN (division becomes singular near threshold). Points with
    |VP1-VP2| < min_probe_delta are also masked. The default 1 uV guard is a
    configurable numerical/engineering floor, not a claimed instrument
    resolution; use probe_quality.assess_probe_quality for SNR and uncertainty.
    Set min_probe_delta=0 only for deliberately unguarded numerical diagnostics.
    If current_sign is +1 or -1, the numerator is current_sign*IDS and negative
    signed results are masked; this is the audited scientific path. The default
    None retains the legacy |IDS| numerical helper and must not be used to
    establish current-polarity validity.
    """
    vg, ids, vp1, vp2 = (_check_1d(n, a) for n, a in
                         (("vg", vg), ("ids", ids), ("vp1", vp1), ("vp2", vp2)))
    if not np.isfinite(min_probe_delta) or min_probe_delta < 0:
        raise ValueError("min_probe_delta must be finite and non-negative")
    if current_sign not in (None, -1, 1):
        raise ValueError("current_sign must be None, -1 or +1")
    signed_current = np.abs(ids) if current_sign is None else current_sign * ids
    overdrive = np.abs(vg - vth)
    denom = overdrive * np.abs(vp1 - vp2) - 0.5 * np.abs(vp1**2 - vp2**2)
    with np.errstate(divide="ignore", invalid="ignore"):
        mu = D4P / (W * Ci) * signed_current / denom
    invalid = ((overdrive < min_overdrive) |
               (np.abs(vp1 - vp2) < min_probe_delta) |
               (signed_current < 0) |
               ~np.isfinite(mu) | (denom <= 0))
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


def _student_t_95(df):
    """Two-sided 95% Student-t critical value without a SciPy dependency.

    The tabulated values are interpolated in 1/df.  This is only used for
    coefficient intervals, not for the point estimates or goodness of fit.
    """
    table = {
        1: 12.7062, 2: 4.3027, 3: 3.1824, 4: 2.7764, 5: 2.5706,
        6: 2.4469, 7: 2.3646, 8: 2.3060, 9: 2.2622, 10: 2.2281,
        11: 2.2010, 12: 2.1788, 13: 2.1604, 14: 2.1448, 15: 2.1314,
        16: 2.1199, 17: 2.1098, 18: 2.1009, 19: 2.0930, 20: 2.0860,
        21: 2.0796, 22: 2.0739, 23: 2.0687, 24: 2.0639, 25: 2.0595,
        26: 2.0555, 27: 2.0518, 28: 2.0484, 29: 2.0452, 30: 2.0423,
        40: 2.0211, 50: 2.0086, 60: 2.0003, 80: 1.9901,
        100: 1.9840, 120: 1.9799,
    }
    if df >= 120:
        return 1.96
    degrees = np.array(sorted(table), dtype=float)
    values = np.array([table[int(d)] for d in degrees])
    return float(np.interp(1.0 / df, (1.0 / degrees)[::-1], values[::-1]))


def _line_statistics(x, y, slope, intercept, resid, mu, mu_scale,
                     saturation=False):
    """OLS uncertainty conditional on the measured gate-voltage design.

    These are within-sweep coefficient uncertainties under independent,
    identically distributed, homoscedastic measurement errors.  They are not
    uncertainties between devices and do not treat sweep points as replicates.
    """
    n = len(x)
    df = n - 2
    centered = x - np.mean(x)
    sxx = float(np.sum(centered**2))
    ss_res = float(np.sum(resid**2))
    if df <= 0 or sxx <= 0:
        return dict(residual_df=df, residual_variance=None,
                    standard_errors=None, ci95=None,
                    slope_se=None, intercept_se=None, mu_se=None)
    variance = ss_res / df
    slope_se = float(np.sqrt(variance / sxx))
    intercept_se = float(np.sqrt(variance * (1.0 / n + np.mean(x)**2 / sxx)))
    if saturation:
        # Delta-method standard error for mu = mu_scale * slope**2.
        mu_se = float(2.0 * mu_scale * abs(slope) * slope_se)
    else:
        mu_se = float(mu_scale * slope_se)
    tcrit = _student_t_95(df)
    se = dict(slope=slope_se, intercept=intercept_se, mu=mu_se)
    ci = {
        "slope": [float(slope - tcrit * slope_se),
                  float(slope + tcrit * slope_se)],
        "intercept": [float(intercept - tcrit * intercept_se),
                      float(intercept + tcrit * intercept_se)],
        # Transforming the slope interval avoids a negative lower mobility
        # bound for saturation, where mobility is quadratic in slope.
        "mu": ([0.0 if ((slope - tcrit * slope_se) *
                         (slope + tcrit * slope_se) <= 0) else
                float(mu_scale * min((slope - tcrit * slope_se)**2,
                                    (slope + tcrit * slope_se)**2)),
                float(mu_scale * max((slope - tcrit * slope_se)**2,
                                    (slope + tcrit * slope_se)**2))]
               if saturation else
               [float(max(0.0, mu - tcrit * mu_se)),
                float(mu + tcrit * mu_se)]),
    }
    return dict(residual_df=df, residual_variance=float(variance),
                standard_errors=se, ci95=ci, slope_se=slope_se,
                intercept_se=intercept_se, mu_se=mu_se)


def _simple_line(x, y):
    centered = x - np.mean(x)
    denominator = float(np.sum(centered**2))
    if denominator <= 0:
        raise ValueError("bootstrap sample has no gate-voltage variation")
    slope = float(np.sum(centered * (y - np.mean(y))) / denominator)
    intercept = float(np.mean(y) - slope * np.mean(x))
    return slope, intercept


def _bootstrap_line(x, y, slope, intercept, mu_scale, saturation,
                    n_bootstrap, method, random_state):
    """Deterministic, seeded residual or pairs bootstrap for a single sweep."""
    if not n_bootstrap:
        return None
    if n_bootstrap < 1 or int(n_bootstrap) != n_bootstrap:
        raise ValueError("n_bootstrap must be a non-negative integer")
    if method not in ("residual", "pairs"):
        raise ValueError("bootstrap_method must be 'residual' or 'pairs'")
    rng = np.random.default_rng(random_state)
    fitted = slope * x + intercept
    residuals = y - fitted
    samples = {"slope": [], "intercept": [], "mu": []}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for _ in range(int(n_bootstrap)):
            try:
                if method == "residual":
                    # Centering prevents a finite-sample residual mean offset.
                    errors = rng.choice(residuals - np.mean(residuals),
                                        size=len(x), replace=True)
                    xb, yb = x, fitted + errors
                else:
                    indices = rng.integers(0, len(x), size=len(x))
                    xb, yb = x[indices], y[indices]
                b_slope, b_intercept = _simple_line(xb, yb)
            except ValueError:
                continue
            b_mu = (mu_scale * b_slope**2 if saturation
                    else mu_scale * abs(b_slope))
            samples["slope"].append(b_slope)
            samples["intercept"].append(b_intercept)
            samples["mu"].append(float(b_mu))
    estimates = {}
    for name, values in samples.items():
        values = np.asarray(values, dtype=float)
        estimates[name] = {
            "n_successful": int(values.size),
            "se": float(np.std(values, ddof=1)) if values.size > 1 else None,
            "ci95": [float(v) for v in np.percentile(values, [2.5, 97.5])]
                    if values.size else None,
        }
    assumptions = [
        "Uncertainty is conditional on this single measured sweep; sweep points are not device replicates.",
        "The bootstrap does not estimate device-to-device variability, systematic error, or model-selection error.",
    ]
    if method == "residual":
        assumptions.append(
            "Gate voltages are fixed and fit residuals are independent, exchangeable, and homoscedastic."
        )
    else:
        assumptions.append(
            "(VG, response) pairs are independent and exchangeable draws from the population being fitted; this is often questionable for an ordered sweep."
        )
    return dict(method=method, n_requested=int(n_bootstrap),
                random_state=int(random_state), estimates=estimates,
                assumptions=assumptions, interval_method="percentile")


def _finish_fit(vg, response, mask, slope, intercept, resid, r2, ss_res,
                mu, vth_x, fit_range, mu_scale, saturation,
                n_bootstrap, bootstrap_method, random_state):
    result = dict(mu=float(mu), slope=float(slope), intercept=float(intercept),
                  r2=float(r2), vth_x=float(vth_x), n=int(mask.sum()),
                  fit_range=tuple(fit_range), ss_res=float(ss_res))
    used = np.flatnonzero(mask)
    result.update(residuals=[float(v) for v in resid],
                  used_indices=[int(v) for v in used],
                  excluded_indices=[int(v) for v in np.flatnonzero(~mask)])
    result.update(_line_statistics(vg[mask], response, slope, intercept,
                                   resid, mu, mu_scale, saturation))
    result["uncertainty_assumptions"] = [
        "OLS standard errors assume independent, homoscedastic measurement residuals with zero mean and a correctly specified local linear model.",
        "Intervals describe within-sweep fit uncertainty conditional on VG, not device replicates or systematic/model error.",
    ]
    result["bootstrap"] = _bootstrap_line(
        vg[mask], response, slope, intercept, mu_scale, saturation,
        n_bootstrap, bootstrap_method, random_state)
    return result


def fit_linear_regime(vg, ids, vds, L, W, Ci, fit_range,
                      n_bootstrap=0, bootstrap_method="residual",
                      random_state=0):
    """Least-squares mobility from the linear-regime transfer slope.

    Fits IDS vs VG within fit_range=(vg_lo, vg_hi); slope -> transconductance:
        mu_fit = L / (W * Ci * |VDS|) * |slope|
    The original return keys are preserved.  Additional keys contain residuals,
    original-array used/excluded indices, OLS standard errors and 95% Student-t
    intervals.  ``residuals[i]`` corresponds to ``used_indices[i]``.

    Set ``n_bootstrap`` to a positive integer for a seeded residual or pairs
    bootstrap.  Residual bootstrap assumes a fixed VG design and independent,
    homoscedastic residuals; pairs bootstrap assumes independent exchangeable
    (VG, IDS) pairs, often questionable for an ordered sweep.  Neither treats
    points as device replicates or includes between-device/systematic error.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    if vg.size != ids.size:
        raise ValueError("vg and ids must have the same length")
    m = (vg >= min(fit_range)) & (vg <= max(fit_range))
    m &= np.isfinite(vg) & np.isfinite(ids)
    if m.sum() < 3:
        raise ValueError("fit_range contains fewer than 3 finite points")
    if np.unique(vg[m]).size < 2:
        raise ValueError("fit_range contains fewer than 2 distinct VG values")
    slope, intercept = np.polyfit(vg[m], ids[m], 1)
    resid = ids[m] - (slope * vg[m] + intercept)
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((ids[m] - ids[m].mean())**2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
    mu_scale = abs(L / (W * Ci) / abs(vds))
    mu = mu_scale * abs(slope)
    return _finish_fit(
        vg, ids, m, slope, intercept, resid, r2, ss_res, mu,
        -intercept / slope if slope != 0 else np.nan, fit_range, mu_scale,
        False, n_bootstrap, bootstrap_method, random_state)


def fit_saturation_regime(vg, ids, L, W, Ci, fit_range,
                          n_bootstrap=0, bootstrap_method="residual",
                          random_state=0):
    """Least-squares saturation mobility from sqrt(|IDS|) vs VG (Eq. 2 basis).

    mu_fit = 2L / (W * Ci) * slope^2 ; vth_x from the intercept.
    Residuals are in sqrt(A), not A.  The added uncertainty and bootstrap
    outputs have the same single-sweep assumptions as ``fit_linear_regime``;
    mobility intervals use the delta method/transformed slope interval.
    """
    vg, ids = _check_1d("vg", vg), _check_1d("ids", ids)
    if vg.size != ids.size:
        raise ValueError("vg and ids must have the same length")
    root = np.sqrt(np.abs(ids))
    m = ((vg >= min(fit_range)) & (vg <= max(fit_range)) &
         np.isfinite(vg) & np.isfinite(ids))
    if m.sum() < 3:
        raise ValueError("fit_range contains fewer than 3 finite points")
    if np.unique(vg[m]).size < 2:
        raise ValueError("fit_range contains fewer than 2 distinct VG values")
    slope, intercept = np.polyfit(vg[m], root[m], 1)
    resid = root[m] - (slope * vg[m] + intercept)
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((root[m] - root[m].mean())**2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else np.nan
    mu_scale = abs(2.0 * L / (W * Ci))
    mu = mu_scale * slope**2
    return _finish_fit(
        vg, root, m, slope, intercept, resid, r2, ss_res, mu,
        -intercept / slope if slope != 0 else np.nan, fit_range, mu_scale,
        True, n_bootstrap, bootstrap_method, random_state)
