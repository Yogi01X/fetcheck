"""Standalone transfer-curve shape and fit-quality diagnostics.

This module deliberately does not import or modify record processing.  Split
sweep branches before calling: a single call diagnoses one ordered branch.

Physical normalization
----------------------
For holes (p-type), ``U = VTH - VG`` and ``J = -IDS``; for electrons
(n-type), ``U = VG - VTH`` and ``J = +IDS``.  Thus positive U is the
nominal accumulation side, J retains the measured signed current, and a normal
accumulation curve has increasing ``abs(J)`` with increasing U.
Local transconductance is reported as ``d(abs(J))/dU`` on the actual, possibly
non-uniform U grid.  Reversing a current array without reversing VG therefore
produces a wrong accumulation direction even when a linear fit has R2 = 1.

Main API
--------
``assess_transfer_quality(...)`` returns ``(summary, masks)``.  ``summary``
contains only JSON-friendly values (non-finite numbers become ``None``).
``masks`` is a dictionary of equal-length 1-D numpy boolean arrays on the
original point grid: ``valid``, ``fit_window``, ``overdrive``, ``used``,
``excluded``, ``wrong_current_polarity``, ``monotonicity_violation``, and
``nonpositive_local_gm``.  The last two mark both endpoints of each flagged
adjacent pair.  Shape violations remain in the fit: they are diagnosed, not
silently removed.  ``summary['excluded_points']`` gives every excluded original
index and its reasons; fit residuals align with ``summary['fit']['used_indices']``.

R2 is never a stand-alone reliability decision.  All numerical cutoffs in
``DEFAULT_THRESHOLDS`` are configurable, explicitly reported engineering
screening assumptions, not universal physical constants.  Missing optional
hysteresis, sweep-rate, leakage, or resolution evidence returns NOTE/unknown,
never a claim that the corresponding effect is absent.
"""

from __future__ import annotations

import numpy as np

from . import mobility


DEFAULT_THRESHOLDS = {
    "min_overdrive_V": 0.0,
    "min_expected_current_sign_fraction": 0.95,
    "min_positive_gm_fraction": 0.80,
    "max_nonmonotonic_fraction": 0.10,
    "max_gm_relative_iqr": 0.50,
    "max_gm_sign_change_fraction": 0.10,
    "min_r2": 0.95,
    "max_fit_window_relative_mu_change": 0.10,
    "max_threshold_relative_mu_change": 0.10,
}


def _note(assessment, evidence):
    return {
        "status": "NOTE",
        "assessment": assessment,
        "result": "unknown",
        "reason": "Required evidence was not supplied; absence of evidence is not evidence of reliability.",
        "required_evidence": evidence,
    }


def _json_value(value):
    """Convert numpy/scalar containers to strict JSON-compatible values."""
    if isinstance(value, dict):
        return {str(k): _json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(v) for v in value]
    if isinstance(value, np.ndarray):
        return _json_value(value.tolist())
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if np.isfinite(value) else None
    return value


def _polarity(carrier_type):
    value = str(carrier_type).strip().lower()
    if value in ("p", "p-type", "ptype", "hole", "holes"):
        return "hole", -1.0, "VTH - VG", "-IDS"
    if value in ("n", "n-type", "ntype", "electron", "electrons"):
        return "electron", 1.0, "VG - VTH", "+IDS"
    raise ValueError("carrier_type must identify holes/p-type or electrons/n-type")


def _check_curve(vg, ids):
    vg = np.asarray(vg, dtype=float)
    ids = np.asarray(ids, dtype=float)
    if vg.ndim != 1 or ids.ndim != 1:
        raise ValueError("vg and ids must be 1-D arrays (split sweep branches first)")
    if vg.size != ids.size:
        raise ValueError("vg and ids must have the same length")
    if vg.size < 3:
        raise ValueError("at least 3 sweep points are required")
    return vg, ids


def normalize_accumulation(vg, ids, vth, carrier_type):
    """Return polarity-normalized numpy arrays ``(U, J)`` on the input grid.

    Holes: U=VTH-VG, J=-IDS.  Electrons: U=VG-VTH, J=+IDS.
    No sorting, smoothing, interpolation, sign erasure, or sign inference is performed.
    Non-finite inputs propagate as NaN and are excluded by the main assessment.
    """
    vg, ids = _check_curve(vg, ids)
    _, expected_sign, _, _ = _polarity(carrier_type)
    if not np.isfinite(vth):
        raise ValueError("vth must be finite")
    u = expected_sign * (np.asarray(vg) - float(vth))
    # expected_sign=-1 gives VTH-VG; expected_sign=+1 gives VG-VTH.
    j = expected_sign * ids
    return u, j


def _threshold_values(overrides):
    values = dict(DEFAULT_THRESHOLDS)
    if overrides is not None:
        unknown = set(overrides) - set(values)
        if unknown:
            raise ValueError("unknown quality thresholds: %s" % sorted(unknown))
        values.update(overrides)
    for key, value in values.items():
        if not np.isfinite(value):
            raise ValueError("threshold %s must be finite" % key)
    if values["min_positive_gm_fraction"] < 0 or values["min_positive_gm_fraction"] > 1:
        raise ValueError("min_positive_gm_fraction must be between 0 and 1")
    return values


def _accumulation_metrics(vg, ids, u, j, used, expected_sign):
    indices = np.flatnonzero(used)
    order = indices[np.argsort(u[indices], kind="stable")]
    pair_indices = []
    gm = []
    for left, right in zip(order[:-1], order[1:]):
        du = float(u[right] - u[left])
        if du <= 0:
            continue  # duplicate U has no defined local derivative
        pair_indices.append((int(left), int(right)))
        gm.append(float((abs(j[right]) - abs(j[left])) / du))
    gm_array = np.asarray(gm, dtype=float)
    n_pairs = gm_array.size
    if n_pairs:
        scale = max(float(np.median(np.abs(gm_array))), np.finfo(float).tiny)
        tolerance = 1e-12 * scale
        positive = gm_array > tolerance
        negative = gm_array < -tolerance
        positive_fraction = float(np.mean(positive))
        negative_fraction = float(np.mean(negative))
        nonzero_sign = np.sign(gm_array[np.abs(gm_array) > tolerance])
        n_changes = int(np.sum(nonzero_sign[1:] * nonzero_sign[:-1] < 0)) \
            if nonzero_sign.size > 1 else 0
        sign_change_fraction = float(n_changes / max(1, nonzero_sign.size - 1))
        median_abs = float(np.median(np.abs(gm_array)))
        q25, q75 = np.percentile(np.abs(gm_array), [25, 75])
        relative_iqr = float((q75 - q25) / median_abs) if median_abs > 0 else None
        median_gm = float(np.median(gm_array))
    else:
        tolerance = 0.0
        positive = np.zeros(0, dtype=bool)
        negative = np.zeros(0, dtype=bool)
        positive_fraction = negative_fraction = None
        sign_change_fraction = relative_iqr = median_gm = None
        n_changes = 0

    monotonicity_mask = np.zeros(vg.size, dtype=bool)
    nonpositive_mask = np.zeros(vg.size, dtype=bool)
    violating_pairs = []
    nonpositive_pairs = []
    for k, (left, right) in enumerate(pair_indices):
        if negative[k]:
            monotonicity_mask[[left, right]] = True
            violating_pairs.append([left, right])
        if not positive[k]:
            nonpositive_mask[[left, right]] = True
            nonpositive_pairs.append([left, right])

    if indices.size:
        expected = expected_sign * ids[indices]
        wrong = expected < 0
        zero = ids[indices] == 0
        sign_fraction = float(np.mean(expected > 0))
        n_wrong = int(np.sum(wrong))
        n_zero = int(np.sum(zero))
    else:
        sign_fraction = None
        n_wrong = n_zero = 0
    wrong_polarity = np.zeros(vg.size, dtype=bool)
    wrong_polarity[indices] = expected_sign * ids[indices] < 0
    return {
        "n_local_pairs": int(n_pairs),
        "local_gm_A_per_V": [float(v) for v in gm_array],
        "local_pair_indices": [list(pair) for pair in pair_indices],
        "positive_gm_fraction": positive_fraction,
        "negative_gm_fraction": negative_fraction,
        "median_local_gm_A_per_V": median_gm,
        "gm_relative_iqr": relative_iqr,
        "gm_sign_changes": n_changes,
        "gm_sign_change_fraction": sign_change_fraction,
        "nonmonotonic_fraction": negative_fraction,
        "violating_pair_indices": violating_pairs,
        "nonpositive_pair_indices": nonpositive_pairs,
        "expected_current_sign_fraction": sign_fraction,
        "n_wrong_current_polarity": n_wrong,
        "n_zero_current": n_zero,
        "gm_zero_tolerance_A_per_V": float(tolerance),
    }, monotonicity_mask, nonpositive_mask, wrong_polarity


def _raw_fit(vg, ids, regime, vds, L, W, Ci, fit_range):
    if regime == "linear":
        return mobility.fit_linear_regime(vg, ids, vds, L, W, Ci, fit_range)
    if regime == "saturation":
        return mobility.fit_saturation_regime(vg, ids, L, W, Ci, fit_range)
    raise ValueError("regime must be 'linear' or 'saturation'")


def _fit_subset(vg, ids, mask, regime, vds, L, W, Ci, fit_range):
    original_indices = np.flatnonzero(mask)
    fit = _raw_fit(vg[mask], ids[mask], regime, vds, L, W, Ci, fit_range)
    local_used = np.asarray(fit["used_indices"], dtype=int)
    global_used = original_indices[local_used]
    fit["used_indices"] = [int(v) for v in global_used]
    fit["excluded_indices"] = [int(v) for v in np.flatnonzero(
        ~np.isin(np.arange(vg.size), global_used))]
    return fit


def _relative_change(value, reference):
    if value is None or reference is None:
        return None
    if not np.isfinite(value) or not np.isfinite(reference):
        return None
    if reference == 0:
        return 0.0 if value == 0 else None
    return float(abs(value - reference) / abs(reference))


def _window_sensitivity(vg, ids, valid, u, regime, vds, L, W, Ci,
                        windows, base_fit, thresholds):
    if windows is None:
        return _note("fit-window sensitivity",
                     "Supply fit_window_ranges=[(lo, hi), ...] for a sensitivity analysis.")
    entries = []
    changes = []
    for window in windows:
        if len(window) != 2:
            raise ValueError("each fit window must contain (lo, hi)")
        lo, hi = float(min(window)), float(max(window))
        mask = valid & (vg >= lo) & (vg <= hi) & (u >= thresholds["min_overdrive_V"])
        entry = {"fit_range_V": [lo, hi], "n_candidates": int(mask.sum())}
        if mask.sum() < 3:
            entry.update(status="NOTE", result="unknown", reason="Fewer than 3 usable points.")
        else:
            try:
                fit = _fit_subset(vg, ids, mask, regime, vds, L, W, Ci, (lo, hi))
            except ValueError as exc:
                entry.update(status="NOTE", result="unknown", reason=str(exc))
            else:
                change = _relative_change(fit["mu"], base_fit["mu"])
                if change is not None:
                    changes.append(change)
                entry.update(status="OK", n_used=fit["n"], mu=fit["mu"],
                             slope=fit["slope"], r2=fit["r2"], vth_x=fit["vth_x"],
                             relative_mu_change=change, used_indices=fit["used_indices"])
        entries.append(entry)
    maximum = max(changes) if changes else None
    limit = thresholds["max_fit_window_relative_mu_change"]
    flagged = maximum is not None and maximum > limit
    return {
        "status": "CAUTION" if flagged else ("OK" if entries else "NOTE"),
        "result": "sensitive" if flagged else ("not_sensitive_at_supplied_windows" if entries else "unknown"),
        "evaluations": entries,
        "max_relative_mu_change": maximum,
        "engineering_limit": limit,
        "note": "Only the supplied alternative windows are tested.",
    }


def _threshold_sensitivity(vg, ids, valid, carrier_type, regime, vds, L, W, Ci,
                           fit_range, candidates, base_fit, base_wrong, thresholds):
    if candidates is None:
        return _note("threshold sensitivity",
                     "Supply threshold_candidates_V=[...] for a sensitivity analysis.")
    _, expected_sign, _, _ = _polarity(carrier_type)
    entries = []
    changes = []
    direction_changes = []
    for candidate in candidates:
        candidate = float(candidate)
        if not np.isfinite(candidate):
            raise ValueError("threshold candidates must be finite")
        candidate_u = expected_sign * (vg - candidate)
        candidate_j = expected_sign * ids
        mask = (valid & (vg >= min(fit_range)) & (vg <= max(fit_range)) &
                (candidate_u >= thresholds["min_overdrive_V"]))
        entry = {"vth_V": candidate, "n_candidates": int(mask.sum())}
        if mask.sum() < 3:
            entry.update(status="NOTE", result="unknown", reason="Fewer than 3 usable points.")
        else:
            try:
                fit = _fit_subset(vg, ids, mask, regime, vds, L, W, Ci, fit_range)
                metrics, _, _, _ = _accumulation_metrics(
                    vg, ids, candidate_u, candidate_j, mask, expected_sign)
            except ValueError as exc:
                entry.update(status="NOTE", result="unknown", reason=str(exc))
            else:
                change = _relative_change(fit["mu"], base_fit["mu"])
                if change is not None:
                    changes.append(change)
                wrong = (metrics["positive_gm_fraction"] is None or
                         metrics["positive_gm_fraction"] < thresholds["min_positive_gm_fraction"] or
                         (metrics["median_local_gm_A_per_V"] is not None and
                          metrics["median_local_gm_A_per_V"] < 0))
                if wrong != base_wrong:
                    direction_changes.append(candidate)
                entry.update(status="OK", n_used=fit["n"], mu=fit["mu"],
                             slope=fit["slope"], r2=fit["r2"], vth_x=fit["vth_x"],
                             relative_mu_change=change, used_indices=fit["used_indices"],
                             wrong_accumulation_direction=wrong,
                             positive_gm_fraction=metrics["positive_gm_fraction"])
        entries.append(entry)
    maximum = max(changes) if changes else None
    limit = thresholds["max_threshold_relative_mu_change"]
    flagged = ((maximum is not None and maximum > limit) or bool(direction_changes))
    return {
        "status": "CAUTION" if flagged else ("OK" if entries else "NOTE"),
        "result": "sensitive" if flagged else ("not_sensitive_at_supplied_thresholds" if entries else "unknown"),
        "threshold_candidates_V": [float(v) for v in candidates],
        "evaluations": entries,
        "max_relative_mu_change": maximum,
        "engineering_limit": limit,
        "accumulation_direction_changes_at_V": direction_changes,
        "note": "Changing VTH changes the nominal accumulation/overdrive mask; it does not by itself validate VTH.",
    }


def assess_transfer_quality(vg, ids, vth, carrier_type, fit_range,
                            regime="linear", vds=None, L=None, W=None, Ci=None,
                            fit_window_ranges=None, threshold_candidates=None,
                            thresholds=None, hysteresis=None, sweep_rate=None,
                            leakage=None, current_resolution=None, regime_mask=None):
    """Diagnose one transfer branch and return ``(JSON summary, numpy masks)``.

    Required fit arguments mirror ``mobility.fit_linear_regime`` or
    ``mobility.fit_saturation_regime``.  Points are used when finite, inside
    ``fit_range`` and at ``U >= min_overdrive_V``.  Alternative fit windows and
    VTH values are optional; if absent their sensitivity is explicitly unknown.
    Optional ancillary arguments accept the dictionaries returned by the four
    assessment helpers below.  No record/schema integration is performed.
    """
    vg, ids = _check_curve(vg, ids)
    carrier, expected_sign, u_definition, j_definition = _polarity(carrier_type)
    config = _threshold_values(thresholds)
    if len(fit_range) != 2 or not np.all(np.isfinite(fit_range)):
        raise ValueError("fit_range must contain two finite voltages")
    fit_range = (float(min(fit_range)), float(max(fit_range)))
    u, j = normalize_accumulation(vg, ids, vth, carrier_type)
    valid = np.isfinite(vg) & np.isfinite(ids) & np.isfinite(u) & np.isfinite(j)
    if regime_mask is None:
        regime_mask = np.ones(vg.size, dtype=bool)
    else:
        regime_mask = np.asarray(regime_mask, dtype=bool)
        if regime_mask.shape != vg.shape:
            raise ValueError("regime_mask must be a Boolean array aligned with vg")
    eligible = valid & regime_mask
    fit_window = valid & (vg >= fit_range[0]) & (vg <= fit_range[1])
    overdrive = valid & (u >= config["min_overdrive_V"])
    used = fit_window & overdrive & regime_mask
    if used.sum() < 3:
        raise ValueError("fewer than 3 finite accumulation points in fit_range")
    fit = _fit_subset(vg, ids, used, regime, vds, L, W, Ci, fit_range)
    metrics, monotonicity_mask, nonpositive_mask, wrong_polarity = \
        _accumulation_metrics(vg, ids, u, j, used, expected_sign)

    positive_fraction = metrics["positive_gm_fraction"]
    wrong_direction = bool(
        positive_fraction is None or
        positive_fraction < config["min_positive_gm_fraction"] or
        (metrics["median_local_gm_A_per_V"] is not None and
         metrics["median_local_gm_A_per_V"] < 0)
    )
    wrong_sign = bool(
        metrics["expected_current_sign_fraction"] is None or
        metrics["expected_current_sign_fraction"] < config["min_expected_current_sign_fraction"]
    )
    nonmonotonic = bool(
        metrics["nonmonotonic_fraction"] is None or
        metrics["nonmonotonic_fraction"] > config["max_nonmonotonic_fraction"]
    )
    unstable_gm = bool(
        (metrics["gm_relative_iqr"] is not None and
         metrics["gm_relative_iqr"] > config["max_gm_relative_iqr"]) or
        (metrics["gm_sign_change_fraction"] is not None and
         metrics["gm_sign_change_fraction"] > config["max_gm_sign_change_fraction"])
    )
    low_r2 = not np.isfinite(fit["r2"]) or fit["r2"] < config["min_r2"]
    drain_polarity_wrong = bool(
        vds is None or not np.isfinite(vds) or expected_sign * float(vds) <= 0)

    metrics.update(
        wrong_accumulation_direction=wrong_direction,
        current_polarity_inconsistent=wrong_sign,
        drain_polarity_inconsistent=drain_polarity_wrong,
        nonmonotonic=nonmonotonic,
        local_gm_unstable=unstable_gm,
        accumulation_definition="Normal accumulation requires d(abs(J))/dU > 0 locally and in its robust trend.",
        current_polarity_definition="Expected signed IDS is negative for holes and positive for electrons; zero-current points are counted separately.",
    )
    window_result = _window_sensitivity(
        vg, ids, eligible, u, regime, vds, L, W, Ci,
        fit_window_ranges, fit, config)
    threshold_result = _threshold_sensitivity(
        vg, ids, eligible, carrier_type, regime, vds, L, W, Ci,
        fit_range, threshold_candidates, fit, wrong_direction, config)

    flags = []
    if drain_polarity_wrong:
        flags.append({"code": "DRAIN_POLARITY_INCONSISTENT", "severity": "UNRELIABLE",
                      "evidence": "Declared carrier type requires VDS < 0 for holes and VDS > 0 for electrons under the source-grounded convention."})
    if wrong_direction:
        flags.append({"code": "WRONG_ACCUMULATION_DIRECTION", "severity": "UNRELIABLE",
                      "evidence": "Insufficient positive d(abs(J))/dU or a negative robust trend."})
    if wrong_sign:
        flags.append({"code": "CURRENT_POLARITY_INCONSISTENT", "severity": "UNRELIABLE",
                      "evidence": "Measured IDS sign is inconsistent with declared carrier polarity."})
    if nonmonotonic:
        flags.append({"code": "NONMONOTONIC_ACCUMULATION", "severity": "UNRELIABLE",
                      "evidence": "Negative local accumulation steps exceed the configured engineering limit."})
    if unstable_gm:
        flags.append({"code": "LOCAL_TRANSCONDUCTANCE_UNSTABLE", "severity": "CAUTION",
                      "evidence": "Local gm relative IQR or sign-change fraction exceeds its engineering limit."})
    if low_r2:
        flags.append({"code": "LOW_OR_UNDEFINED_R2", "severity": "CAUTION",
                      "evidence": "R2 is supporting evidence only and is never the sole UNRELIABLE decision."})
    if window_result["status"] == "CAUTION":
        flags.append({"code": "FIT_WINDOW_SENSITIVE", "severity": "CAUTION",
                      "evidence": "Mobility changes beyond the configured limit at supplied windows."})
    if threshold_result["status"] == "CAUTION":
        flags.append({"code": "THRESHOLD_SENSITIVE", "severity": "CAUTION",
                      "evidence": "Fit mobility or accumulation direction changes at supplied VTH values."})

    ancillary = {
        "hysteresis": hysteresis if hysteresis is not None else
            _note("hysteresis", "Forward and reverse VG/IDS branches; use assess_hysteresis()."),
        "sweep_rate": sweep_rate if sweep_rate is not None else
            _note("sweep-rate dependence", "At least two rated VG/IDS sweeps; use assess_sweep_rate()."),
        "leakage": leakage if leakage is not None else
            _note("gate leakage", "Measured gate current on the IDS grid; use assess_leakage()."),
        "current_resolution": current_resolution if current_resolution is not None else
            _note("current resolution", "Instrument resolution and/or noise floor; use assess_current_resolution()."),
    }
    for name, result in ancillary.items():
        if result.get("status") == "UNRELIABLE":
            flags.append({"code": name.upper() + "_UNRELIABLE", "severity": "UNRELIABLE",
                          "evidence": "Supplied ancillary assessment exceeded its stated limit."})
        elif result.get("status") == "CAUTION":
            flags.append({"code": name.upper() + "_CAUTION", "severity": "CAUTION",
                          "evidence": "Supplied ancillary assessment exceeded its stated limit."})

    excluded_points = []
    for index in range(vg.size):
        reasons = []
        if not valid[index]:
            reasons.append("non_finite_input")
        if valid[index] and not fit_window[index]:
            reasons.append("outside_fit_window")
        if valid[index] and not overdrive[index]:
            reasons.append("below_min_overdrive")
        if valid[index] and not regime_mask[index]:
            reasons.append("outside_valid_regime")
        if reasons:
            excluded_points.append({"index": index, "reasons": reasons})
    masks = {
        "valid": valid,
        "fit_window": fit_window,
        "overdrive": overdrive,
        "used": used,
        "excluded": ~used,
        "wrong_current_polarity": wrong_polarity,
        "monotonicity_violation": monotonicity_mask,
        "nonpositive_local_gm": nonpositive_mask,
    }
    verdict = ("UNRELIABLE" if any(flag["severity"] == "UNRELIABLE" for flag in flags)
               else "CAUTION" if flags else "PASS")
    summary = {
        "schema": "fetcheck.transfer_quality.v1",
        "verdict": verdict,
        "scope": "Single-sweep transfer-shape and fit diagnostics; not device-to-device reliability certification.",
        "normalization": {
            "carrier_type": carrier,
            "U_definition": u_definition,
            "J_definition": j_definition,
            "U_unit": "V",
            "J_unit": "A",
            "vth_V": float(vth),
        },
        "n_points": int(vg.size),
        "n_valid": int(valid.sum()),
        "n_used": int(used.sum()),
        "used_indices": [int(v) for v in np.flatnonzero(used)],
        "excluded_points": excluded_points,
        "fit": fit,
        "accumulation": metrics,
        "residual_quality": {
            "r2": fit["r2"],
            "ss_res": fit["ss_res"],
            "residual_unit": "A" if regime == "linear" else "sqrt(A)",
            "r2_decision_rule": "R2 alone can at most add CAUTION; it never establishes or rejects reliability alone.",
            "low_or_undefined_r2": low_r2,
        },
        "fit_window_sensitivity": window_result,
        "threshold_sensitivity": threshold_result,
        "ancillary": ancillary,
        "flags": flags,
        "engineering_assumptions": {
            "thresholds": config,
            "status": "Configurable screening heuristics, not universal physical acceptance limits.",
            "decision_policy": "Wrong accumulation/polarity or excessive negative local steps can be UNRELIABLE; R2, gm spread, and sensitivity alone add CAUTION.",
        },
    }
    return _json_value(summary), masks


def _clean_curve(vg, ids):
    vg, ids = _check_curve(vg, ids)
    valid = np.isfinite(vg) & np.isfinite(ids)
    x, y = vg[valid], np.abs(ids[valid])
    if x.size < 2 or np.unique(x).size < 2:
        raise ValueError("a curve needs at least two finite, distinct VG values")
    order = np.argsort(x)
    x, y = x[order], y[order]
    unique_x, inverse = np.unique(x, return_inverse=True)
    if unique_x.size != x.size:
        sums = np.zeros(unique_x.size, dtype=float)
        counts = np.zeros(unique_x.size, dtype=float)
        np.add.at(sums, inverse, y)
        np.add.at(counts, inverse, 1)
        y = sums / counts
        x = unique_x
    return x, y


def assess_hysteresis(vg_forward=None, ids_forward=None,
                      vg_reverse=None, ids_reverse=None,
                      max_normalized_area=0.05):
    """Compare supplied forward/reverse branches on their common VG overlap.

    The area metric is integral(|IDS_forward|-|IDS_reverse| absolute difference)
    divided by VG span and a current scale.  It is descriptive and branch-alignment
    dependent; no time-dependent or trapping mechanism is inferred.
    """
    if any(value is None for value in (vg_forward, ids_forward, vg_reverse, ids_reverse)):
        return _note("hysteresis", "Both forward and reverse VG/IDS branches.")
    xf, yf = _clean_curve(vg_forward, ids_forward)
    xr, yr = _clean_curve(vg_reverse, ids_reverse)
    lo, hi = max(xf[0], xr[0]), min(xf[-1], xr[-1])
    if not hi > lo:
        return _note("hysteresis", "Forward/reverse branches with a non-zero common VG overlap.")
    grid = np.unique(np.concatenate((xf[(xf >= lo) & (xf <= hi)],
                                     xr[(xr >= lo) & (xr <= hi)])))
    if grid.size < 2:
        return _note("hysteresis", "At least two comparison positions in the common VG overlap.")
    forward = np.interp(grid, xf, yf)
    reverse = np.interp(grid, xr, yr)
    difference = np.abs(forward - reverse)
    scale = max(float(np.max(np.concatenate((forward, reverse)))), np.finfo(float).tiny)
    integral = float(np.sum(0.5 * (difference[:-1] + difference[1:]) * np.diff(grid)))
    area = float(integral / ((hi - lo) * scale))
    result = {
        "assessment": "hysteresis",
        "result": "measurable_branch_separation" if area > max_normalized_area else "below_engineering_area_limit",
        "status": "CAUTION" if area > max_normalized_area else "OK",
        "common_vg_range_V": [float(lo), float(hi)],
        "n_comparison_points": int(grid.size),
        "normalized_area": area,
        "max_normalized_current_difference": float(np.max(difference) / scale),
        "current_scale_A": scale,
        "engineering_assumptions": {"max_normalized_area": float(max_normalized_area)},
        "limitations": "Interpolation and branch alignment affect this descriptive metric; no mechanism is inferred.",
    }
    return _json_value(result)


def assess_sweep_rate(sweeps=None, max_normalized_difference=0.10):
    """Assess only supplied rated sweeps; fewer than two rates gives NOTE.

    Each sweep is a mapping with ``rate_V_s`` (or ``sweep_rate_V_s``), ``vg_V``
    and ``ids_A``.  Every later sweep is interpolated onto the common overlap
    with the first.  This is a shape-difference screen, not a kinetic model.
    """
    if not sweeps or len(sweeps) < 2:
        return _note("sweep-rate dependence",
                     "At least two mappings with rate_V_s, vg_V and ids_A.")
    cleaned = []
    for sweep in sweeps:
        rate = sweep.get("rate_V_s", sweep.get("sweep_rate_V_s"))
        if rate is None or not np.isfinite(rate) or rate <= 0:
            raise ValueError("each sweep needs a finite positive rate_V_s")
        x, y = _clean_curve(sweep["vg_V"], sweep["ids_A"])
        cleaned.append((float(rate), x, y))
    reference_rate, reference_x, reference_y = cleaned[0]
    comparisons = []
    worst = 0.0
    for rate, x, y in cleaned[1:]:
        lo, hi = max(reference_x[0], x[0]), min(reference_x[-1], x[-1])
        if not hi > lo:
            comparisons.append({"rate_V_s": rate, "status": "NOTE", "result": "unknown",
                                "reason": "No common VG overlap with reference."})
            continue
        grid = np.unique(np.concatenate((reference_x[(reference_x >= lo) & (reference_x <= hi)],
                                         x[(x >= lo) & (x <= hi)])))
        reference = np.interp(grid, reference_x, reference_y)
        comparison = np.interp(grid, x, y)
        scale = max(float(np.max(np.abs(reference))), np.finfo(float).tiny)
        difference = float(np.max(np.abs(reference - comparison)) / scale)
        worst = max(worst, difference)
        comparisons.append({"reference_rate_V_s": reference_rate, "rate_V_s": rate,
                            "status": "OK", "max_normalized_current_difference": difference,
                            "common_vg_range_V": [float(lo), float(hi)]})
    n_compared = sum(item.get("status") == "OK" for item in comparisons)
    if n_compared == 0:
        return _note("sweep-rate dependence",
                     "At least two rated sweeps with a non-zero common VG overlap.")
    return _json_value({
        "assessment": "sweep-rate dependence",
        "status": "CAUTION" if worst > max_normalized_difference else "OK",
        "result": "rate_dependent_at_engineering_limit" if worst > max_normalized_difference else "below_engineering_difference_limit",
        "n_compared": int(n_compared),
        "comparisons": comparisons,
        "max_normalized_current_difference": worst,
        "engineering_assumptions": {"max_normalized_difference": float(max_normalized_difference)},
        "limitations": "Only supplied rates and pairwise shape differences are assessed; no kinetic mechanism is inferred.",
    })


def assess_leakage(ids=None, gate_current=None, max_gate_to_drain_ratio=0.01,
                   severe_gate_to_drain_ratio=0.10):
    """Return |IG|/|IDS| diagnostics only when gate current is supplied."""
    if ids is None or gate_current is None:
        return _note("gate leakage", "Measured gate current IG on the IDS point grid.")
    ids = np.asarray(ids, dtype=float)
    gate_current = np.asarray(gate_current, dtype=float)
    if ids.ndim != 1 or gate_current.shape != ids.shape:
        raise ValueError("gate_current must be a 1-D array matching ids")
    valid = np.isfinite(ids) & np.isfinite(gate_current) & (np.abs(ids) > 0)
    if not valid.any():
        return _note("gate leakage", "At least one finite IG/IDS pair with non-zero IDS.")
    severe_limit = max(float(severe_gate_to_drain_ratio), float(max_gate_to_drain_ratio))
    ratio = np.abs(gate_current[valid]) / np.abs(ids[valid])
    above = ratio > max_gate_to_drain_ratio
    above_severe = ratio > severe_limit
    if above_severe.any():
        status = "UNRELIABLE"
        result = "severe_gate_leakage_gca_invalid"
        reason = "Gate-to-drain current ratio exceeds severe leakage limit; gradual channel approximation is invalid."
    elif above.any():
        status = "CAUTION"
        result = "above_engineering_ratio_limit"
        reason = None
    else:
        status = "OK"
        result = "below_engineering_ratio_limit"
        reason = None
    payload = {
        "assessment": "gate leakage",
        "status": status,
        "result": result,
        "n_valid": int(valid.sum()),
        "median_abs_ig_over_ids": float(np.median(ratio)),
        "max_abs_ig_over_ids": float(np.max(ratio)),
        "fraction_above_limit": float(np.mean(above)),
        "excluded_zero_or_nonfinite_ids_indices": [int(v) for v in np.flatnonzero(~valid)],
        "engineering_assumptions": {
            "max_gate_to_drain_ratio": float(max_gate_to_drain_ratio),
            "severe_gate_to_drain_ratio": float(severe_limit),
        },
    }
    if reason is not None:
        payload["reason"] = reason
    return _json_value(payload)


def assess_current_resolution(ids=None, resolution_A=None, noise_floor_A=None,
                              max_unresolved_fraction=0.05):
    """Compare |IDS| with supplied instrument resolution/noise evidence.

    Missing resolution and noise-floor evidence yields NOTE/unknown.  A supplied
    value is treated as an instrument specification, not inferred from smoothness.
    """
    if ids is None or (resolution_A is None and noise_floor_A is None):
        return _note("current resolution", "IDS plus instrument resolution_A and/or noise_floor_A.")
    ids = np.asarray(ids, dtype=float)
    if ids.ndim != 1:
        raise ValueError("ids must be a 1-D array")
    for name, value in (("resolution_A", resolution_A), ("noise_floor_A", noise_floor_A)):
        if value is not None and (not np.isfinite(value) or value < 0):
            raise ValueError("%s must be finite and non-negative" % name)
    finite = np.isfinite(ids)
    if not finite.any():
        return _note("current resolution", "At least one finite IDS value with instrument evidence.")
    unresolved = finite & (np.abs(ids) <= resolution_A) if resolution_A is not None else None
    below_noise = finite & (np.abs(ids) <= noise_floor_A) if noise_floor_A is not None else None
    affected = np.zeros(ids.size, dtype=bool)
    if unresolved is not None:
        affected |= unresolved
    if below_noise is not None:
        affected |= below_noise
    fraction = float(np.sum(affected) / max(1, np.sum(finite)))
    status = "CAUTION" if fraction > max_unresolved_fraction else "OK"
    return _json_value({
        "assessment": "current resolution",
        "status": status,
        "result": "points_near_supplied_resolution_or_noise" if status == "CAUTION" else "points_above_supplied_limits",
        "n_finite": int(finite.sum()),
        "n_unresolved": int(unresolved.sum()) if unresolved is not None else None,
        "n_below_noise": int(below_noise.sum()) if below_noise is not None else None,
        "affected_fraction": fraction,
        "affected_indices": [int(v) for v in np.flatnonzero(affected)],
        "instrument_evidence": {"resolution_A": resolution_A, "noise_floor_A": noise_floor_A},
        "engineering_assumptions": {"max_unresolved_fraction": float(max_unresolved_fraction)},
        "limitations": "No noise or resolution is inferred from the smoothness of the transfer curve.",
    })
