"""Standalone measurement-quality diagnostics for gated 4PP FET data.

The public entry point is :func:`assess_probe_quality`.  It deliberately does
not depend on ``record.py`` and returns only JSON-serialisable values.  Geometry
is in cm, capacitance in F/cm^2, and mobility in cm^2/(V s).  The source contact
is assumed to be at 0 V.  For holes VDS, IDS, VP1 and VP2 are normally negative;
VP1 is the drain-side probe and VP2 the source-side probe.  The reverse sign
convention applies to electrons.

``current_sign_convention`` and ``voltage_sign_convention`` accept ``physics``
(default) or the explicit whole-branch ``instrument_reversed`` declaration.
``source_potential_V`` defaults to 0. Raw signed arrays are retained in the
result. ``current_detection_limit_A`` and ``current_measurement_status``
separate censored, failed and supported true-low-current measurements.

Precision options
-----------------
``min_probe_delta_V`` is an independent numerical/engineering guard (default
1e-6 V), not a claim that every instrument can resolve 1 uV.  Other options are:

* ``min_overdrive_V`` (default 0), ``min_snr`` (default 3), and optional
  ``min_current_snr`` (default: ``min_snr``).
* ``probe_voltage_resolution_V`` and ``probe_voltage_noise_V``: each may be a
  scalar, a two-element ``[vp1, vp2]`` sequence, or a ``{"vp1": ..., "vp2":
  ...}`` mapping.  ``vp1_resolution_V``, ``vp2_resolution_V``,
  ``vp1_noise_V`` and ``vp2_noise_V`` are equivalent per-probe options.
* ``current_resolution_A`` and optional ``current_noise_A``.
* ``threshold_uncertainty_V`` and ``probe_spacing_uncertainty_cm``; all
  uncertainties/noises are one standard deviation.  Resolutions are full
  quantisation steps and contribute ``resolution/sqrt(12)``.
* ``probe_saturation``: a Boolean array aligned with VG; True excludes a point.
* ``probe_input_resistance_ohm`` (scalar/pair/mapping) or directly supplied
  ``probe_loading_ratio``.  ``min_probe_loading_ratio`` defaults to 100.
  Input resistance is screened against ``abs(VP/IDS)`` at each probe.  This is
  only a local loading screen, not proof of non-invasiveness.
* ``min_probe_spacing_cm``, ``min_probe_edge_cm`` and
  ``probe_bounds_tolerance_V`` provide optional stricter geometry/bounds rules.

Uncertainty model
-----------------
For independent errors, with ``a = vp1-vp2``, ``b = vp1**2-vp2**2``,
``O = abs(vg-vth)``, signed physical current ``J = sign*IDS`` after the declared
instrument convention, and Hofstein denominator
``D = O*abs(a) - abs(b)/2``, mobility is ``mu = K*J/D``. Current sign,
continuity, gate trend and local conductance are checked before this quotient
can become a recommendation. Detection/SNR, valid count/fraction, median
influence and seeded perturbation stability are additional gates. Away from the
already-invalid points where a sign argument is zero, the implemented exact
piecewise derivatives are::

    dD/dvth = -sign(vg-vth)*abs(a)
    dD/dvp1 =  O*sign(a) - vp1*sign(b)
    dD/dvp2 = -O*sign(a) + vp2*sign(b)
    dmu/dx  = -mu/D * dD/dx       (x = vth, vp1, vp2)
    |dmu/dids| = abs(mu)/abs(ids)
    dmu/dd4p = mu/d4p

The reported uncertainty is the quadrature sum of the *available* current,
probe-voltage, threshold and probe-spacing contributions.  If any requested
precision metadata are absent, ``uncertainty.status`` and its check are NOTE,
``uncertainty.complete`` is false, and a numerical partial uncertainty is only
a lower bound.  Missing saturation or probe-loading evidence likewise remains
NOTE/UNKNOWN; it is never silently treated as a passing reliability check.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import numpy as np


DEFAULT_MIN_PROBE_DELTA_V = 1.0e-6
DEFAULT_MIN_SNR = 3.0


def _json_value(value):
    """Convert NumPy values and non-finite floats to strict JSON values."""
    if isinstance(value, Mapping):
        return {str(k): _json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_json_value(v) for v in value.tolist()]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(float(value)) else None
    return value


def _array(name, value):
    arr = np.asarray(value, dtype=float)
    if arr.ndim != 1 or arr.size == 0:
        raise ValueError(f"{name} must be a non-empty 1-D array")
    return arr


def _finite_scalar(name, value, *, positive=False, nonnegative=False):
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite scalar") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite scalar")
    if positive and result <= 0:
        raise ValueError(f"{name} must be > 0")
    if nonnegative and result < 0:
        raise ValueError(f"{name} must be >= 0")
    return result


def _option(options, name, default, *, positive=False, nonnegative=False):
    return _finite_scalar(name, options.get(name, default),
                          positive=positive, nonnegative=nonnegative)


def _integer_option(options, name, default, *, positive=False):
    value = _option(options, name, default, positive=positive, nonnegative=not positive)
    if int(value) != value:
        raise ValueError(f"{name} must be an integer")
    return int(value)


def _optional_scalar(options, name, *, nonnegative=True):
    value = options.get(name)
    if value is None:
        return None
    return _finite_scalar(name, value, nonnegative=nonnegative)


def _pair_option(options, name, alias1, alias2, *, nonnegative=True):
    """Return two optional floats from a scalar/pair/mapping or two aliases."""
    value = options.get(name)
    if value is None and (alias1 in options or alias2 in options):
        values = [options.get(alias1), options.get(alias2)]
    elif value is None:
        return [None, None]
    elif isinstance(value, Mapping):
        values = [value.get("vp1"), value.get("vp2")]
    elif np.isscalar(value):
        values = [value, value]
    else:
        values = list(value)
        if len(values) != 2:
            raise ValueError(f"{name} must be a scalar, a VP1/VP2 pair, or a mapping")
    result = []
    for label, item in zip(("VP1", "VP2"), values):
        if item is None:
            result.append(None)
        else:
            result.append(_finite_scalar(f"{name} {label}", item,
                                         nonnegative=nonnegative))
    return result


def _combined_sigma(resolution, noise):
    if resolution is None and noise is None:
        return None
    variance = 0.0
    if resolution is not None:
        variance += resolution * resolution / 12.0
    if noise is not None:
        variance += noise * noise
    return math.sqrt(variance)


def _drain_array(vds, n):
    arr = np.asarray(vds, dtype=float)
    if arr.ndim == 0:
        return np.full(n, float(arr))
    if arr.ndim != 1 or arr.shape != (n,):
        raise ValueError("vds must be a scalar or an array aligned with vg")
    return arr


def _add_check(checks, check_id, flag, detail, value=None, indices=None,
               status=None, blocking=None):
    check = {"id": check_id, "flag": flag, "detail": detail, "value": value}
    if indices is not None:
        check["indices"] = [int(i) for i in indices]
    if status is not None:
        check["status"] = status
    if blocking is not None:
        check["recommendation_blocking"] = bool(blocking)
    checks.append(check)


def _sigma_array(sigma, n):
    return np.full(n, np.nan) if sigma is None else np.full(n, sigma, dtype=float)


def _median_stability(mu, valid_mask, max_iqr, severe_iqr, max_loo):
    """Return robust-dispersion diagnostics without removing apparent outliers."""
    checks = []
    values = np.asarray(mu)[valid_mask]
    values = values[np.isfinite(values)]
    if values.size == 0:
        return {"status": "unknown", "n": 0}, checks
    median = float(np.median(values))
    q25, q75 = np.percentile(values, [25, 75])
    relative_iqr = float((q75 - q25) / abs(median)) if median != 0 else None
    mad = float(np.median(np.abs(values - median)))
    robust_scale = 1.4826 * mad
    tolerance = 1e-12 * max(1.0, abs(median))
    outliers = (np.abs(values - median) > 3.5 * robust_scale if robust_scale > tolerance
                else np.abs(values - median) > tolerance)
    outlier_fraction = float(np.mean(outliers))
    loo_change = None
    if values.size >= 3:
        loo_change = max(abs(float(np.median(np.delete(values, i))) - median) / abs(median)
                         if median != 0 else (0.0 if np.median(np.delete(values, i)) == median else np.inf)
                         for i in range(values.size))
    dispersion_flag = ("FAIL" if relative_iqr is not None and relative_iqr > severe_iqr else
                       "WARN" if relative_iqr is not None and relative_iqr > max_iqr else "OK")
    _add_check(checks, "mobility_dispersion", dispersion_flag,
               "Gate dependence is described, not automatically rejected; severe robust dispersion beyond the configured limit blocks recommendation.",
               {"median": median, "relative_iqr": relative_iqr,
                "warning_engineering_limit": max_iqr,
                "blocking_engineering_limit": severe_iqr},
               blocking=dispersion_flag == "FAIL")
    influence_flag = ("FAIL" if loo_change is not None and loo_change > 2.5 * max_loo else
                      "WARN" if ((loo_change is not None and loo_change > max_loo) or outlier_fraction > 0) else "OK")
    _add_check(checks, "median_outlier_influence", influence_flag,
               "Leave-one-out median sensitivity and robust outliers are reported; outliers are not silently removed.",
               {"max_leave_one_out_relative_change": loo_change,
                "robust_outlier_fraction": outlier_fraction,
                "robust_outlier_indices_within_valid": [int(i) for i in np.flatnonzero(outliers)],
                "warning_engineering_limit": max_loo},
               blocking=influence_flag == "FAIL")
    summary = {"status": "evaluated", "n": int(values.size), "median": median,
               "q25": q25, "q75": q75, "relative_iqr": relative_iqr,
               "mad": mad, "max_leave_one_out_relative_change": loo_change,
               "outlier_fraction": outlier_fraction}
    return summary, checks


def _perturbation_stability(vg, ids, vp1, vp2, vth, d4p, W, Ci, sign,
                            valid_mask, sigma_i, sigma_v, threshold_sigma,
                            spacing_sigma, n_perturbations, seed,
                            max_relative_std, max_failure_fraction):
    """Monte Carlo stability of the median using only declared metrology."""
    checks = []
    missing = []
    if sigma_i is None:
        missing.append("current_precision")
    if sigma_v[0] is None and sigma_v[1] is None:
        missing.append("probe_voltage_precision")
    if n_perturbations < 1:
        missing.append("n_perturbations")
    if missing or np.sum(valid_mask) < 1:
        _add_check(checks, "perturbation_stability", "NOTE",
                   "Perturbation stability is unknown without declared current/probe precision and replicates.",
                   {"missing": missing, "n_perturbations": n_perturbations},
                   status="unknown", blocking=False)
        return {"status": "unknown", "missing": missing}, checks
    indices = np.flatnonzero(valid_mask)
    rng = np.random.default_rng(seed)
    trial_medians = []
    failed_points = 0
    total_points = 0
    for _ in range(n_perturbations):
        i_trial = ids[indices] + rng.normal(0.0, sigma_i, len(indices))
        p1_trial = vp1[indices] + (rng.normal(0.0, sigma_v[0], len(indices)) if sigma_v[0] is not None else 0.0)
        p2_trial = vp2[indices] + (rng.normal(0.0, sigma_v[1], len(indices)) if sigma_v[1] is not None else 0.0)
        vth_trial = vth + (rng.normal(0.0, threshold_sigma) if threshold_sigma is not None else 0.0)
        d4p_trial = d4p + (rng.normal(0.0, spacing_sigma) if spacing_sigma is not None else 0.0)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            overdrive = np.abs(vg[indices] - vth_trial)
            delta = p1_trial - p2_trial
            denominator = overdrive * np.abs(delta) - 0.5 * np.abs(p1_trial**2 - p2_trial**2)
            mu_trial = d4p_trial / (W * Ci) * (sign * i_trial) / denominator
        good = np.isfinite(mu_trial) & (denominator > 0) & (sign * i_trial > 0) & (d4p_trial > 0)
        failed_points += int(np.sum(~good))
        total_points += len(indices)
        if np.any(good):
            trial_medians.append(float(np.median(mu_trial[good])))
    trial_medians = np.asarray(trial_medians)
    failure_fraction = failed_points / total_points if total_points else 1.0
    if trial_medians.size:
        center = float(np.median(trial_medians))
        std = float(np.std(trial_medians, ddof=1)) if trial_medians.size > 1 else 0.0
        relative_std = abs(std / center) if center != 0 else None
        ci95 = [float(v) for v in np.percentile(trial_medians, [2.5, 97.5])]
    else:
        center = std = relative_std = None
        ci95 = None
    unstable = (relative_std is None or relative_std > max_relative_std or
                failure_fraction > max_failure_fraction)
    _add_check(checks, "perturbation_stability", "FAIL" if unstable else "OK",
               "Seeded independent measurement perturbations test median stability; they are not device replicates.",
               {"relative_standard_deviation": relative_std,
                "failed_point_fraction": failure_fraction,
                "engineering_max_relative_std": max_relative_std,
                "engineering_max_failure_fraction": max_failure_fraction},
               blocking=unstable)
    return {"status": "evaluated", "n_perturbations": n_perturbations,
            "seed": seed, "median_of_trial_medians": center,
            "trial_standard_deviation": std, "relative_standard_deviation": relative_std,
            "ci95": ci95, "failed_point_fraction": failure_fraction,
            "assumptions": "Independent Gaussian one-sigma instrument errors; no device-to-device replication."}, checks


def assess_probe_quality(vg, ids, vp1, vp2, vds, vth, L, W, Ci, d4p,
                         carrier_type, options=None):
    """Assess standalone 4PP data and propagate a documented mu uncertainty.

    Parameters use the units and sign conventions in the module docstring.
    ``vds`` may be scalar or per-point.  Structural input errors raise
    ``ValueError``; physical/metrological failures are returned as exclusions.

    The result contains ``checks`` (the project's OK/NOTE/WARN/FAIL records),
    ``check_status`` (an ID-to-flag convenience mapping), ``valid``,
    ``valid_mask``, ``used_indices``, ``excluded_indices``, parallel
    ``exclusion_reasons`` and an ``excluded`` index/reasons list.  Raw and
    used-only Hofstein mobility arrays are supplied alongside per-point
    uncertainty arrays.  ``None`` denotes a non-finite/unavailable value, so
    ``json.dumps(result, allow_nan=False)`` is supported.
    """
    if not isinstance(options, Mapping):
        if options is not None:
            raise ValueError("options must be a mapping")
        options = {}
    carrier = str(carrier_type).strip().lower()
    if carrier not in ("hole", "electron"):
        raise ValueError("carrier_type must be 'hole' or 'electron'")
    sign = -1.0 if carrier == "hole" else 1.0
    current_convention = str(options.get("current_sign_convention", "physics")).strip().lower()
    voltage_convention = str(options.get("voltage_sign_convention", "physics")).strip().lower()
    allowed_conventions = {"physics", "instrument_reversed"}
    if current_convention not in allowed_conventions or voltage_convention not in allowed_conventions:
        raise ValueError("sign conventions must be 'physics' or 'instrument_reversed'")
    current_factor = -1.0 if current_convention == "instrument_reversed" else 1.0
    voltage_factor = -1.0 if voltage_convention == "instrument_reversed" else 1.0

    vg, ids, vp1, vp2 = (_array(name, value) for name, value in
                         (("vg", vg), ("ids", ids), ("vp1", vp1), ("vp2", vp2)))
    n = len(vg)
    if any(len(a) != n for a in (ids, vp1, vp2)):
        raise ValueError("vg, ids, vp1 and vp2 must have equal lengths")
    vds_arr = _drain_array(vds, n)
    raw_ids = ids.copy()
    raw_vp1, raw_vp2, raw_vds = vp1.copy(), vp2.copy(), vds_arr.copy()
    source_reference = _finite_scalar("source_potential_V", options.get("source_potential_V", 0.0))
    # Sign restoration is explicit and recorded; raw signed arrays are retained.
    ids = current_factor * ids
    vp1 = voltage_factor * (vp1 - source_reference)
    vp2 = voltage_factor * (vp2 - source_reference)
    vds_arr = voltage_factor * (vds_arr - source_reference)
    vth = _finite_scalar("vth", vth)
    L = _finite_scalar("L", L, positive=True)
    W = _finite_scalar("W", W, positive=True)
    Ci = _finite_scalar("Ci", Ci, positive=True)
    d4p = _finite_scalar("d4p", d4p, positive=True)

    min_delta = _option(options, "min_probe_delta_V", DEFAULT_MIN_PROBE_DELTA_V,
                        nonnegative=True)
    min_overdrive = _option(options, "min_overdrive_V", 0.0, nonnegative=True)
    min_snr = _option(options, "min_snr", DEFAULT_MIN_SNR, nonnegative=True)
    min_current_snr = _option(options, "min_current_snr", min_snr, nonnegative=True)
    min_denominator = _option(options, "min_denominator_V2", 0.0, nonnegative=True)
    min_spacing = _option(options, "min_probe_spacing_cm", 0.0, nonnegative=True)
    min_edge = _option(options, "min_probe_edge_cm", 0.0, nonnegative=True)
    bounds_tol = _option(options, "probe_bounds_tolerance_V", 0.0, nonnegative=True)
    min_loading = _option(options, "min_probe_loading_ratio", 100.0, positive=True)
    min_valid_points = _integer_option(options, "min_valid_points", 3, positive=True)
    min_valid_fraction = _option(options, "min_valid_fraction", 0.5, nonnegative=True)
    if min_valid_fraction > 1:
        raise ValueError("min_valid_fraction must be <= 1")
    max_negative_gm_fraction = _option(options, "max_4pp_negative_gm_fraction", 0.10, nonnegative=True)
    max_mobility_iqr = _option(options, "max_mobility_relative_iqr", 0.20, nonnegative=True)
    severe_mobility_iqr = _option(options, "severe_mobility_relative_iqr", 1.0, positive=True)
    max_loo_median_change = _option(options, "max_leave_one_out_median_change", 0.10, nonnegative=True)
    max_perturbation_relative_std = _option(options, "max_perturbation_relative_std", 0.20, nonnegative=True)
    max_perturbation_failure = _option(options, "max_perturbation_failure_fraction", 0.05, nonnegative=True)
    if max_negative_gm_fraction > 1 or max_perturbation_failure > 1:
        raise ValueError("fraction thresholds must be <= 1")
    if severe_mobility_iqr < max_mobility_iqr:
        raise ValueError("severe_mobility_relative_iqr must be >= max_mobility_relative_iqr")
    n_perturbations = _integer_option(options, "n_perturbations", 200)
    perturbation_seed = _integer_option(options, "perturbation_seed", 20261216)
    detection_limit = _optional_scalar(options, "current_detection_limit_A")
    measurement_status = str(options.get("current_measurement_status", "unknown")).strip().lower()
    if measurement_status not in {"unknown", "measured", "true_low_current", "failed"}:
        raise ValueError("current_measurement_status must be unknown, measured, true_low_current or failed")

    resolution = _pair_option(options, "probe_voltage_resolution_V",
                              "vp1_resolution_V", "vp2_resolution_V")
    noise = _pair_option(options, "probe_voltage_noise_V",
                         "vp1_noise_V", "vp2_noise_V")
    current_resolution = _optional_scalar(options, "current_resolution_A")
    current_noise = _optional_scalar(options, "current_noise_A")
    threshold_sigma = _optional_scalar(options, "threshold_uncertainty_V")
    spacing_sigma = _optional_scalar(options, "probe_spacing_uncertainty_cm")

    checks = []
    reasons = [[] for _ in range(n)]

    def exclude(mask, reason):
        for index in np.flatnonzero(mask):
            label = reason
            if label not in reasons[index]:
                reasons[index].append(label)

    finite_input = (np.isfinite(vg) & np.isfinite(ids) & np.isfinite(vp1) &
                    np.isfinite(vp2) & np.isfinite(vds_arr))
    exclude(~finite_input, "nonfinite_input")
    _add_check(checks, "finite_input", "OK" if np.all(finite_input) else "FAIL",
               "All input samples are finite." if np.all(finite_input) else
               "Non-finite samples are excluded.",
               int(np.sum(~finite_input)), np.flatnonzero(~finite_input))

    polarity_ok = np.isfinite(vds_arr) & (sign * vds_arr > 0)
    expected = "VDS < 0 V" if carrier == "hole" else "VDS > 0 V"
    exclude(~polarity_ok, "drain_polarity")
    _add_check(checks, "drain_polarity", "OK" if np.all(polarity_ok) else "FAIL",
               f"{carrier}-type convention requires {expected}; "
               f"the declared source reference is {source_reference:g} V.", {"expected": expected,
                                  "failed_points": int(np.sum(~polarity_ok))},
               np.flatnonzero(~polarity_ok))

    p1mag, p2mag = sign * vp1, sign * vp2
    delta = vp1 - vp2
    abs_delta = np.abs(delta)
    order_ok = np.isfinite(delta) & (sign * delta > 0)
    exclude(~order_ok, "probe_order")
    _add_check(checks, "probe_order", "OK" if np.all(order_ok) else "FAIL",
               "VP1 (drain side) must have larger potential-drop magnitude "
               "than VP2 (source side).", int(np.sum(~order_ok)),
               np.flatnonzero(~order_ok))

    bounds_ok = (finite_input & (p1mag >= -bounds_tol) & (p2mag >= -bounds_tol) &
                 (p1mag <= np.abs(vds_arr) + bounds_tol) &
                 (p2mag <= np.abs(vds_arr) + bounds_tol))
    exclude(~bounds_ok, "probe_outside_source_drain_bounds")
    _add_check(checks, "probe_bounds", "OK" if np.all(bounds_ok) else "FAIL",
               "Both probe potentials must lie between the declared source reference and "
               "the declared drain potential after convention restoration.", int(np.sum(~bounds_ok)),
               np.flatnonzero(~bounds_ok))

    overdrive = np.abs(vg - vth)
    accumulating_overdrive = sign * (vg - vth)
    max_probe = np.maximum(p1mag, p2mag)
    accumulation_ok = finite_input & (accumulating_overdrive >= min_overdrive)
    local_physics_ok = finite_input & (max_probe < overdrive)
    local_ok = accumulation_ok & local_physics_ok
    exclude(~local_ok, "local_overdrive")
    local_physics_bad = accumulation_ok & ~local_physics_ok
    _add_check(checks, "local_overdrive", "FAIL" if np.any(local_physics_bad) else "OK",
               f"Accumulation overdrive must be at least {min_overdrive:g} V and "
               "exceed the largest local probe potential drop.",
               {"failed_points": int(np.sum(local_physics_bad)),
                "configured_exclusions": int(np.sum(finite_input & ~accumulation_ok))},
               np.flatnonzero(local_physics_bad))

    # Current QA uses signed, convention-restored quantities before any mobility
    # magnitude or median is formed. Zero/dropout points are not valid on-state
    # measurements; an explicit detection limit distinguishes censored values.
    on_state = accumulation_ok & finite_input
    nonzero = on_state & (ids != 0)
    if detection_limit is not None:
        measurable = nonzero & (np.abs(ids) > detection_limit)
        below_detection = on_state & ~measurable
        exclude(below_detection, "below_current_detection_limit")
        all_below = bool(np.any(on_state) and not np.any(measurable))
        detection_flag = "NOTE" if all_below else ("WARN" if np.any(below_detection) else "OK")
        detection_state = ("below_detection_limit" if all_below else
                           "partially_censored" if np.any(below_detection) else "above_detection_limit")
        detection_detail = ("All on-state currents are at/below the declared detection limit; only an upper-limit/censored interpretation is available."
                            if all_below else "Points at/below the declared detection limit are excluded and remain visible.")
    else:
        measurable = nonzero
        below_detection = on_state & ~nonzero
        exclude(below_detection, "zero_current_or_dropout_unresolved")
        all_below = bool(np.any(on_state) and not np.any(measurable))
        detection_flag = "FAIL" if np.any(below_detection) else "NOTE"
        detection_state = "zero_or_dropout_unresolved" if np.any(below_detection) else "detection_limit_unknown"
        detection_detail = ("Zero/dropout current in the nominal accumulation branch cannot be classified without a detection limit; no reliable zero mobility is reported."
                            if np.any(below_detection) else
                            "Current detection limit is missing; true low current cannot be distinguished from an inadequate measurement.")
    _add_check(checks, "current_detection", detection_flag, detection_detail,
               {"state": detection_state, "detection_limit_A": detection_limit,
                "affected_points": int(np.sum(below_detection))},
               np.flatnonzero(below_detection), status=detection_state,
               blocking=detection_flag == "FAIL" or all_below)

    if measurement_status == "failed":
        evidence_flag = "FAIL"
        evidence_detail = "The measurement channel is explicitly declared failed; numerical values are diagnostic only."
    elif measurement_status == "true_low_current":
        adequate_low_current = detection_limit is not None and current_noise is not None
        evidence_flag = "OK" if adequate_low_current else "FAIL"
        evidence_detail = ("True low current is supported by declared detection and current-noise evidence."
                           if adequate_low_current else
                           "A true-low-current declaration requires both detection-limit and current-noise evidence.")
    elif measurement_status == "measured":
        evidence_flag = "OK"
        evidence_detail = "The caller declares a functioning measurement channel; this does not replace SNR or polarity checks."
    else:
        evidence_flag = "NOTE"
        evidence_detail = "Measurement-channel status is not independently declared."
    _add_check(checks, "current_measurement_evidence", evidence_flag, evidence_detail,
               {"status": measurement_status},
               blocking=measurement_status in {"failed", "true_low_current"})

    expected_current = sign * ids
    polarity_bad = measurable & (expected_current <= 0)
    exclude(polarity_bad, "current_polarity")
    _add_check(checks, "current_polarity", "FAIL" if np.any(polarity_bad) else "OK",
               "After the declared instrument convention, hole current must be negative and electron current positive; "
               "opposite-sign measurable on-state points block recommendation.",
               {"convention": current_convention, "failed_points": int(np.sum(polarity_bad))},
               np.flatnonzero(polarity_bad), blocking=True)
    measured_signs = np.sign(expected_current[measurable])
    sign_changes = int(np.sum(measured_signs[1:] * measured_signs[:-1] < 0)) if measured_signs.size > 1 else 0
    _add_check(checks, "current_sign_continuity",
               "FAIL" if sign_changes or np.any(polarity_bad) else "OK",
               "Within-branch sign reversals are diagnosed on the original acquisition grid; no absolute value or point deletion can regularize them.",
               {"sign_reversals": sign_changes, "measured_points": int(measured_signs.size)},
               blocking=True)

    trend_points = measurable & (expected_current > 0)
    trend_gm = np.full(n - 1, np.nan)
    trend_pairs = []
    for index in range(n - 1):
        if trend_points[index] and trend_points[index + 1]:
            du = accumulating_overdrive[index + 1] - accumulating_overdrive[index]
            if du != 0:
                trend_gm[index] = ((expected_current[index + 1] - expected_current[index]) / du)
                trend_pairs.append([index, index + 1])
    finite_gm = trend_gm[np.isfinite(trend_gm)]
    negative_gm_fraction = (float(np.mean(finite_gm < 0)) if finite_gm.size else None)
    trend_bad = bool(finite_gm.size and negative_gm_fraction > max_negative_gm_fraction)
    _add_check(checks, "current_gate_trend", "FAIL" if trend_bad else ("OK" if finite_gm.size else "NOTE"),
               "Accumulation requires the signed, convention-restored current magnitude to increase with overdrive; "
               "the negative-local-slope fraction is an engineering screen, not a universal noise threshold.",
               {"negative_gm_fraction": negative_gm_fraction,
                "engineering_max": max_negative_gm_fraction, "pair_indices": trend_pairs},
               blocking=True)

    with np.errstate(divide="ignore", invalid="ignore"):
        local_conductance = ids / delta
    conductance_bad = measurable & (delta != 0) & np.isfinite(local_conductance) & (local_conductance <= 0)
    exclude(conductance_bad, "nonpositive_local_channel_conductance")
    _add_check(checks, "local_channel_conductance", "FAIL" if np.any(conductance_bad) else "OK",
               "Signed G4PP = IDS/(VP1-VP2) must be positive under the declared source-grounded conventions.",
               {"failed_points": int(np.sum(conductance_bad)),
                "unit": "S"}, np.flatnonzero(conductance_bad), blocking=True)

    delta_ok = finite_input & (abs_delta >= min_delta)
    exclude(~delta_ok, "probe_delta_below_guard")
    _add_check(checks, "probe_delta_guard", "OK" if np.all(delta_ok) else "FAIL",
               f"|VP1-VP2| must be >= the independent {min_delta:g} V guard; "
               "a finite Hofstein quotient does not override this guard.",
               {"min_probe_delta_V": min_delta,
                "failed_points": int(np.sum(~delta_ok))},
               np.flatnonzero(~delta_ok))

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        denominator = overdrive * abs_delta - 0.5 * np.abs(vp1 * vp1 - vp2 * vp2)
        mu = d4p / (W * Ci) * expected_current / denominator
    denominator_ok = (finite_input & np.isfinite(denominator) &
                      (denominator > min_denominator) & np.isfinite(mu) & (mu >= 0))
    exclude(~denominator_ok, "invalid_hofstein_denominator")
    _add_check(checks, "hofstein_denominator", "OK" if np.all(denominator_ok) else "FAIL",
               f"D must be finite, > {min_denominator:g} V^2, and yield finite "
               "non-negative mobility.", int(np.sum(~denominator_ok)),
               np.flatnonzero(~denominator_ok))

    edge = 0.5 * (L - d4p)
    spacing_ok = d4p < L and d4p >= min_spacing and edge >= min_edge
    if not spacing_ok:
        exclude(np.ones(n, dtype=bool), "geometry_or_probe_spacing")
    _add_check(checks, "geometry_probe_spacing", "OK" if spacing_ok else "FAIL",
               "Require positive geometry, D4P < L, configured minimum probe "
               "spacing, and symmetric minimum edge clearance.",
               {"L_cm": L, "W_cm": W, "Ci_F_cm2": Ci, "d4p_cm": d4p,
                "equal_edge_clearance_cm": edge, "L_over_W": L / W,
                "min_probe_spacing_cm": min_spacing, "min_probe_edge_cm": min_edge})
    if not spacing_ok:
        checks[-1]["indices"] = list(range(n))

    saturation_value = options.get("probe_saturation")
    if saturation_value is None:
        saturation = np.zeros(n, dtype=bool)
        _add_check(checks, "probe_saturation", "NOTE",
                   "No probe-saturation array/evidence supplied; saturation "
                   "outside the static local-overdrive screen is UNKNOWN.",
                   status="UNKNOWN")
    else:
        raw_saturation = np.asarray(saturation_value)
        if raw_saturation.dtype != np.bool_ or raw_saturation.shape != (n,):
            raise ValueError("probe_saturation must be a Boolean array aligned with vg")
        saturation = raw_saturation.astype(bool, copy=False)
        exclude(saturation, "probe_saturation")
        _add_check(checks, "probe_saturation", "FAIL" if np.any(saturation) else "OK",
                   "Explicitly saturated probe samples are excluded." if np.any(saturation)
                   else "The supplied probe-saturation array is clear.",
                   int(np.sum(saturation)), np.flatnonzero(saturation))

    sigma_v = [_combined_sigma(resolution[j], noise[j]) for j in range(2)]
    sigma_v1 = _sigma_array(sigma_v[0], n)
    sigma_v2 = _sigma_array(sigma_v[1], n)
    with np.errstate(invalid="ignore", divide="ignore"):
        sigma_delta = np.sqrt(sigma_v1 * sigma_v1 + sigma_v2 * sigma_v2)
        delta_snr = abs_delta / sigma_delta
    snr_known = np.isfinite(sigma_delta)
    snr_bad = snr_known & (sigma_delta > 0) & (delta_snr < min_snr)
    exclude(snr_bad, "probe_delta_snr")
    if np.any(snr_bad):
        snr_flag = "FAIL"
    elif not np.all(snr_known) or any(value is None for value in resolution + noise):
        snr_flag = "NOTE"
    else:
        snr_flag = "OK"
    _add_check(checks, "probe_delta_snr", snr_flag,
               f"Delta SNR = |VP1-VP2|/sqrt(sigma_VP1^2+sigma_VP2^2), "
               f"with minimum {min_snr:g}; missing probe precision remains NOTE.",
               {"minimum": min_snr, "failed_points": int(np.sum(snr_bad)),
                "unknown_points": int(np.sum(~snr_known))},
               np.flatnonzero(snr_bad))

    sigma_i_value = _combined_sigma(current_resolution, current_noise)
    if sigma_i_value is None:
        _add_check(checks, "current_snr", "NOTE",
                   "Current resolution is missing; current SNR and its mu "
                   "uncertainty contribution are UNKNOWN.", status="UNKNOWN")
        current_snr = np.full(n, np.nan)
        current_snr_bad = np.zeros(n, dtype=bool)
    else:
        if sigma_i_value > 0:
            current_snr = np.abs(ids) / sigma_i_value
            low_snr = np.isfinite(current_snr) & (current_snr < min_current_snr)
            current_snr_bad = low_snr & ~below_detection
            censored_low_snr = low_snr & below_detection
        else:
            current_snr = np.full(n, np.inf)
            current_snr_bad = np.zeros(n, dtype=bool)
            censored_low_snr = np.zeros(n, dtype=bool)
        exclude(current_snr_bad, "current_snr")
        snr_flag = ("FAIL" if np.any(current_snr_bad) else
                    "NOTE" if all_below else
                    "WARN" if np.any(censored_low_snr) else "OK")
        _add_check(checks, "current_snr", snr_flag,
                   f"Current SNR = |IDS|/sigma_IDS must be >= {min_current_snr:g}; "
                   "values already classified as below detection remain censored, not reliable zero measurements.",
                   {"failed_points": int(np.sum(current_snr_bad)),
                    "censored_points": int(np.sum(censored_low_snr))},
                   np.flatnonzero(current_snr_bad), blocking=False)

    # Optional loading screen.  Direct ratios take precedence if supplied.
    direct_loading = _pair_option(options, "probe_loading_ratio",
                                  "vp1_loading_ratio", "vp2_loading_ratio")
    input_resistance = _pair_option(options, "probe_input_resistance_ohm",
                                    "vp1_input_resistance_ohm",
                                    "vp2_input_resistance_ohm")
    loading_ratio = np.full((2, n), np.nan)
    loading_evaluable = np.zeros((2, n), dtype=bool)
    if any(value is not None for value in direct_loading):
        for row, value in enumerate(direct_loading):
            if value is not None:
                loading_ratio[row, :] = value
                loading_evaluable[row, :] = True
        loading_basis = "caller-supplied VP1/VP2 loading ratios"
    elif any(value is not None for value in input_resistance):
        with np.errstate(divide="ignore", invalid="ignore"):
            for row, (rin, potential) in enumerate(zip(input_resistance, (vp1, vp2))):
                if rin is not None:
                    loading_ratio[row, :] = rin * np.abs(ids) / np.abs(potential)
                    loading_evaluable[row, :] = (np.isfinite(ids) & (ids != 0) &
                                                 np.isfinite(potential))
        loading_basis = "Rin*abs(IDS/VP), a local screening ratio"
    else:
        loading_basis = None
    loading_bad = loading_evaluable & (loading_ratio < min_loading)
    loading_bad_any = np.any(loading_bad, axis=0)
    exclude(loading_bad_any, "probe_loading")
    if loading_basis is None:
        _add_check(checks, "probe_loading", "NOTE",
                   "No probe input resistance/loading ratio supplied; probe "
                   "invasiveness is UNKNOWN.", status="UNKNOWN")
    else:
        loading_flag = ("FAIL" if np.any(loading_bad) else
                        "NOTE" if not np.all(loading_evaluable) else "OK")
        _add_check(checks, "probe_loading", loading_flag,
                   f"Loading screen uses {loading_basis}; require ratio >= "
                   f"{min_loading:g}. This screen alone cannot prove "
                   "non-invasiveness.",
                   {"minimum_ratio": min_loading,
                    "failed_points": int(np.sum(loading_bad_any)),
                    "unknown_points": int(np.sum(~np.all(loading_evaluable, axis=0)))},
                   np.flatnonzero(loading_bad_any),
                   status="UNKNOWN" if loading_flag == "NOTE" else None)

    # Analytical first-order variance propagation for the Hofstein expression.
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        sign_a = np.sign(delta)
        sign_b = np.sign(vp1 * vp1 - vp2 * vp2)
        d_d_vth = -np.sign(vg - vth) * abs_delta
        d_d_vp1 = overdrive * sign_a - vp1 * sign_b
        d_d_vp2 = -overdrive * sign_a + vp2 * sign_b
        scale = mu / denominator
        u_vth = np.abs(scale * d_d_vth) * threshold_sigma if threshold_sigma is not None else np.full(n, np.nan)
        u_vp1 = np.abs(scale * d_d_vp1) * sigma_v1
        u_vp2 = np.abs(scale * d_d_vp2) * sigma_v2
        u_probe = np.sqrt(np.nansum(np.stack((u_vp1, u_vp2)), axis=0))
        both_probe_unknown = np.isnan(u_vp1) & np.isnan(u_vp2)
        u_probe = np.where(both_probe_unknown, np.nan, u_probe)
        u_current = (np.abs(mu) * _sigma_array(sigma_i_value, n) / np.abs(ids)
                     if sigma_i_value is not None else np.full(n, np.nan))
        u_spacing = (np.abs(mu) * spacing_sigma / d4p
                     if spacing_sigma is not None else np.full(n, np.nan))
        components = np.stack((u_probe, u_vth, u_current, u_spacing))
        known_component = np.any(np.isfinite(components), axis=0)
        u_mu = np.sqrt(np.nansum(components * components, axis=0))
        u_mu = np.where(known_component, u_mu, np.nan)
        relative_u = u_mu / np.abs(mu)
        sigma_denominator = np.sqrt(np.nansum(np.stack((
            np.abs(d_d_vp1) * sigma_v1,
            np.abs(d_d_vp2) * sigma_v2,
            np.abs(d_d_vth) * (threshold_sigma if threshold_sigma is not None else np.nan)
        )), axis=0))
        denominator_known = (sigma_v[0] is not None or sigma_v[1] is not None or
                             threshold_sigma is not None)
        if not denominator_known:
            sigma_denominator[:] = np.nan

    required_precision = {
        "vp1_resolution_V": resolution[0] is not None,
        "vp2_resolution_V": resolution[1] is not None,
        "vp1_noise_V": noise[0] is not None,
        "vp2_noise_V": noise[1] is not None,
        "current_resolution_A": current_resolution is not None,
        "threshold_uncertainty_V": threshold_sigma is not None,
        "probe_spacing_uncertainty_cm": spacing_sigma is not None,
    }
    missing_precision = [name for name, present in required_precision.items() if not present]
    uncertainty_complete = not missing_precision
    _add_check(checks, "uncertainty_precision", "OK" if uncertainty_complete else "NOTE",
               "All requested 1-sigma/quantisation inputs are present; the "
               "uncertainty budget covers only the documented terms." if uncertainty_complete
               else "Incomplete precision metadata: " + ", ".join(missing_precision) +
                    ". Available uncertainty is a lower bound; complete reliability "
                    "is not established.",
               {"missing": missing_precision, "complete": uncertainty_complete})

    valid_mask = np.array([not item for item in reasons], dtype=bool)
    used = np.flatnonzero(valid_mask)
    excluded_indices = np.flatnonzero(~valid_mask)
    valid_count = int(np.sum(valid_mask))
    valid_denominator = int(np.sum(accumulation_ok))
    valid_fraction = valid_count / valid_denominator if valid_denominator else 0.0
    count_flag = "OK" if valid_count >= min_valid_points else ("NOTE" if all_below else "FAIL")
    fraction_flag = "OK" if valid_fraction >= min_valid_fraction else ("NOTE" if all_below else "FAIL")
    _add_check(checks, "valid_point_count", count_flag,
               "At least three valid points are required by default; this is a minimum implementation policy, not proof of statistical adequacy.",
               {"valid_points": valid_count, "minimum": min_valid_points},
               blocking=count_flag == "FAIL" or valid_count < min_valid_points)
    _add_check(checks, "valid_point_fraction", fraction_flag,
               "The valid fraction is evaluated after all signed-current, probe and metrology exclusions.",
               {"valid_fraction": valid_fraction, "minimum": min_valid_fraction,
                "population": "accumulation_ok", "population_points": valid_denominator},
               blocking=fraction_flag == "FAIL" or valid_fraction < min_valid_fraction)
    median_stability, median_checks = _median_stability(
        mu, valid_mask, max_mobility_iqr, severe_mobility_iqr, max_loo_median_change)
    checks.extend(median_checks)
    perturbation, perturbation_checks = _perturbation_stability(
        vg, ids, vp1, vp2, vth, d4p, W, Ci, sign,
        valid_mask, sigma_i_value, sigma_v, threshold_sigma, spacing_sigma,
        n_perturbations, perturbation_seed, max_perturbation_relative_std,
        max_perturbation_failure)
    checks.extend(perturbation_checks)
    legacy_blocking = {"drain_polarity", "probe_order", "probe_bounds",
                       "local_overdrive", "hofstein_denominator", "geometry_probe_spacing"}
    blocking_failure = any(
        check["flag"] == "FAIL" and
        (check.get("recommendation_blocking", False) or check["id"] in legacy_blocking)
        for check in checks)
    recommendable = bool(valid_count >= min_valid_points and
                         valid_fraction >= min_valid_fraction and not blocking_failure)
    computationally_calculable = bool(np.any(np.isfinite(mu)))
    if blocking_failure or valid_count < min_valid_points or valid_fraction < min_valid_fraction:
        status = "FAIL" if not all_below else "NOTE"
    elif np.any(~valid_mask):
        status = "CAUTION"
    elif any(check["flag"] in ("NOTE", "WARN", "FAIL") for check in checks):
        status = "NOTE"
    else:
        status = "OK"

    used_mu = np.where(valid_mask, mu, np.nan)
    excluded = [{"index": int(i), "reasons": reasons[i]} for i in excluded_indices]
    uncertainty = {
        "status": "OK" if uncertainty_complete else "NOTE",
        "complete": uncertainty_complete,
        "missing_inputs": missing_precision,
        "is_lower_bound": not uncertainty_complete,
        "coverage": "1-sigma, independent errors, first-order quadrature",
        "mu_standard_uncertainty_cm2_Vs": u_mu,
        "mu_relative_standard_uncertainty": relative_u,
        "denominator_standard_uncertainty_V2": sigma_denominator,
        "components_cm2_Vs": {
            "probe_voltage": u_probe,
            "vp1": u_vp1,
            "vp2": u_vp2,
            "threshold": u_vth,
            "current": u_current,
            "probe_spacing": u_spacing,
        },
        "derivatives": {
            "denominator": "D=abs(vg-vth)*abs(vp1-vp2)-0.5*abs(vp1**2-vp2**2)",
            "vth": "dD/dvth=-sign(vg-vth)*abs(vp1-vp2); dmu/dvth=-mu/D*dD/dvth",
            "vp1": "dD/dvp1=abs(vg-vth)*sign(vp1-vp2)-vp1*sign(vp1**2-vp2**2)",
            "vp2": "dD/dvp2=-abs(vg-vth)*sign(vp1-vp2)+vp2*sign(vp1**2-vp2**2)",
            "current": "abs(dmu/dids)=abs(mu)/abs(ids)",
            "probe_spacing": "dmu/dd4p=mu/d4p",
        },
        "not_included": "L, W, Ci and other unreported systematics are not included.",
    }

    result = {
        "status": status,
        "valid": bool(np.any(valid_mask)),
        "computationally_calculable": computationally_calculable,
        "scientifically_recommendable": recommendable,
        "recommendation_blocking_failures": [
            check["id"] for check in checks if check["flag"] == "FAIL" and
            (check.get("recommendation_blocking", False) or check["id"] in legacy_blocking)],
        "reliability_complete": bool(recommendable and status == "OK" and np.all(valid_mask)),
        "sign_conventions": {
            "current": current_convention, "voltage": voltage_convention,
            "current_factor": current_factor, "voltage_factor": voltage_factor,
            "source_potential_V": source_reference,
            "carrier_type": carrier,
            "raw_arrays_preserved": True,
        },
        "raw_signed": {"ids_A": raw_ids, "vp1_V": raw_vp1, "vp2_V": raw_vp2,
                       "vds_V": raw_vds},
        "convention_restored_signed": {"ids_A": ids, "vp1_V": vp1, "vp2_V": vp2,
                                       "vds_V": vds_arr},
        "local_channel_conductance_S": local_conductance,
        "gate_trend_local_gm_A_per_V": trend_gm,
        "median_stability": median_stability,
        "perturbation_stability": perturbation,
        "diagnostic_median_finite_cm2_Vs": (
            float(np.median(mu[np.isfinite(mu) & (denominator > 0)]))
            if np.any(np.isfinite(mu) & (denominator > 0)) else None),
        "valid_point_count": valid_count,
        "valid_point_fraction": valid_fraction,
        "valid_population_mask": accumulation_ok,
        "valid_population_points": valid_denominator,
        "carrier_type": carrier,
        "checks": checks,
        "check_status": {check["id"]: check["flag"] for check in checks},
        "valid_mask": valid_mask,
        "used_indices": used,
        "excluded_indices": excluded_indices,
        "exclusion_reasons": reasons,
        "excluded": excluded,
        "overdrive_V": overdrive,
        "probe_delta_V": delta,
        "probe_delta_snr": delta_snr,
        "current_snr": current_snr,
        "denominator_V2": denominator,
        "mu_cm2_Vs": mu,
        "used_mu_cm2_Vs": used_mu,
        "mu_standard_uncertainty_cm2_Vs": u_mu,
        "mu_uncertainty_cm2_Vs": u_mu,
        "uncertainty": uncertainty,
        "configuration": {
            "min_probe_delta_V": min_delta,
            "min_overdrive_V": min_overdrive,
            "min_snr": min_snr,
            "min_current_snr": min_current_snr,
            "min_denominator_V2": min_denominator,
            "min_probe_spacing_cm": min_spacing,
            "min_probe_edge_cm": min_edge,
            "probe_bounds_tolerance_V": bounds_tol,
            "min_probe_loading_ratio": min_loading,
            "probe_voltage_resolution_V": resolution,
            "probe_voltage_noise_V": noise,
            "current_resolution_A": current_resolution,
            "current_noise_A": current_noise,
            "threshold_uncertainty_V": threshold_sigma,
            "probe_spacing_uncertainty_cm": spacing_sigma,
            "current_detection_limit_A": detection_limit,
            "current_measurement_status": measurement_status,
            "min_valid_points": min_valid_points,
            "min_valid_fraction": min_valid_fraction,
            "max_4pp_negative_gm_fraction": max_negative_gm_fraction,
            "max_mobility_relative_iqr": max_mobility_iqr,
            "severe_mobility_relative_iqr": severe_mobility_iqr,
            "max_leave_one_out_median_change": max_loo_median_change,
            "n_perturbations": n_perturbations,
            "perturbation_seed": perturbation_seed,
            "max_perturbation_relative_std": max_perturbation_relative_std,
            "max_perturbation_failure_fraction": max_perturbation_failure,
        },
    }
    return _json_value(result)


__all__ = ["assess_probe_quality", "DEFAULT_MIN_PROBE_DELTA_V", "DEFAULT_MIN_SNR"]
