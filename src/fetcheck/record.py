"""FET record adapter for OECheck 0.2. Pure record -> report; never edits input."""
from __future__ import annotations

from copy import deepcopy
import numpy as np

from . import mobility, reliability, diagnostics, transfer_quality, probe_quality
from ._report import report_for, add_check, estimate, finish, invalid, number

VERSION = "0.2.1"

def _mapping(value, name):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(name + " must be an object")
    return value

def _alias(obj, canonical, old, default=None):
    if canonical in obj and old in obj and obj[canonical] != obj[old]:
        raise ValueError("conflicting aliases: " + canonical + "/" + old)
    return obj.get(canonical, obj.get(old, default))

def _normalise(record):
    r = deepcopy(record)
    d = _mapping(r.get("device"), "device")
    g = _mapping(d.get("geometry"), "device.geometry")
    for name, old in (("channel_length_cm", "L_cm"), ("channel_width_cm", "W_cm")):
        if name in g:
            if old in d and d[old] != g[name]:
                raise ValueError("conflicting geometry aliases")
            d[old] = g[name]
    d["Ci_F_cm2"] = _alias(d, "gate_capacitance_F_cm2", "Ci_F_cm2")
    d["d4p_cm"] = _alias(d, "probe_distance_cm", "d4p_cm")
    r["device"] = d
    m = _mapping(r.get("measurement"), "measurement")
    bias = _mapping(m.get("bias"), "measurement.bias")
    if "drain_V" in bias:
        if "vds_V" in m and m["vds_V"] != bias["drain_V"]:
            raise ValueError("conflicting drain bias aliases")
        m["vds_V"] = bias["drain_V"]
    r["measurement"] = m
    curves = _mapping(r.get("curves"), "curves")
    for canonical, old in (("transfer_linear", "transfer_lin"),
                           ("transfer_saturation", "transfer_sat")):
        if canonical in curves:
            if old in curves and curves[old] != curves[canonical]:
                raise ValueError("conflicting curve aliases")
            curves[old] = curves[canonical]
    for c in curves.values():
        if c is not None and isinstance(c, dict) and "bias_drain_V" in c:
            c["vds_V"] = _alias(c, "bias_drain_V", "vds_V")
    r["curves"] = curves
    opt = _mapping(r.get("options"), "options")
    new = _mapping(r.get("analysis_options"), "analysis_options")
    names = {"threshold_V": "vth_V", "fit_range_V": "fit_range_lin",
             "r_refs_V": "r_refs", "fit_range_saturation_V": "fit_range_sat"}
    for key, val in new.items():
        target = names.get(key, key)
        if target in opt and opt[target] != val:
            raise ValueError("conflicting analysis option aliases: " + target)
        opt[target] = val
    effective_technique = m.get("technique")
    if effective_technique is None:
        effective_technique = "fet_4pp" if curves.get("transfer_4pp") else "fet_2p"
    if effective_technique == "fet_4pp" and "fit_range_V" in new:
        if "fit_range_4pp" in opt and opt["fit_range_4pp"] != new["fit_range_V"]:
            raise ValueError("conflicting analysis option aliases: fit_range_4pp")
        opt["fit_range_4pp"] = new["fit_range_V"]
    r["options"] = opt
    _mapping(r.get("reported"), "reported")
    return r

def _curve(c, name, probes=False):
    c = _mapping(c, name)
    keys = ["vg_V", "ids_A"] + (["vp1_V", "vp2_V"] if probes else [])
    if any(k not in c for k in keys):
        raise ValueError(name + " needs " + ", ".join(keys))
    arr = [np.asarray(c[k], dtype=float) for k in keys]
    if any(a.ndim != 1 or len(a) < 3 or not np.all(np.isfinite(a)) for a in arr):
        raise ValueError(name + ": arrays must be finite, 1D, and contain >=3 points")
    if any(a.shape != arr[0].shape for a in arr):
        raise ValueError(name + ": arrays must have equal lengths")
    delta = np.diff(arr[0])
    if not (np.all(delta > 0) or np.all(delta < 0)):
        raise ValueError(name + ": split sweep branches; VG must be strictly monotonic")
    return arr

def _window(value, vg, name):
    if value is None:
        return None
    a = np.asarray(value, dtype=float)
    if a.shape != (2,) or not np.all(np.isfinite(a)) or a[0] == a[1]:
        raise ValueError(name + " needs two distinct finite voltages")
    lo, hi = sorted(a.tolist())
    if lo < min(vg) or hi > max(vg):
        raise ValueError(name + " lies outside the measured VG range")
    return lo, hi

def _check(report, check, namespace):
    add_check(report, namespace, check["flag"], check["detail"], check.get("value"),
              evidence="10.1002/aelm.202400924; configurable screening policy")


def _window_leakage(c, mask, opt):
    """Gate recommendation on the actual fit population, retaining source indices."""
    if c.get("ig_A") is None:
        return transfer_quality.assess_leakage()
    ig = np.asarray(c["ig_A"], dtype=float)
    if ig.shape != mask.shape or not np.all(np.isfinite(ig)):
        raise ValueError("ig_A must be finite and match ids_A")
    ids = np.asarray(c["ids_A"], dtype=float)
    limit = number(opt.get("max_gate_to_drain_ratio", 0.01),
                   "max_gate_to_drain_ratio", positive=True)
    severe_limit = number(opt.get("severe_gate_to_drain_ratio", 0.10),
                          "severe_gate_to_drain_ratio", positive=True)
    result = transfer_quality.assess_leakage(ids[mask], ig[mask], limit, severe_limit)
    result["window_indices"] = np.flatnonzero(mask).tolist()
    if np.any(mask & (ids == 0)):
        result["has_zero_ids_in_window"] = True
        if result.get("status") not in ("CAUTION", "UNRELIABLE"):
            result.update(status="CAUTION", reason="Undefined IG/IDS in selected window.")
        elif "reason" in result:
            result["reason"] = result["reason"] + " Undefined IG/IDS also present in selected window."
        else:
            result["reason"] = (
                "Gate-to-drain ratio exceeds limit on non-zero IDS points; "
                "undefined IG/IDS also present in selected window."
            )
    return result


def _ancillary_assessments(r, c, kind, opt, mask):
    """Evaluate only supplied ancillary evidence; never infer it from smoothness."""
    reverse = r["curves"].get("transfer_" + kind + "_reverse")
    vg_reverse = c.get("vg_reverse_V")
    ids_reverse = c.get("ids_reverse_A")
    if reverse is not None:
        vg_reverse, ids_reverse = reverse.get("vg_V"), reverse.get("ids_A")
    hysteresis = transfer_quality.assess_hysteresis(
        c.get("vg_V"), c.get("ids_A"), vg_reverse, ids_reverse,
        max_normalized_area=number(opt.get("max_hysteresis_area", 0.05),
                                   "max_hysteresis_area", positive=True))
    sweep_rate = transfer_quality.assess_sweep_rate(
        r.get("sweep_rate_series", opt.get("sweep_rate_series")),
        max_normalized_difference=number(opt.get("max_sweep_rate_difference", 0.10),
                                        "max_sweep_rate_difference", positive=True))
    leakage = _window_leakage(c, mask, opt)
    resolution = transfer_quality.assess_current_resolution(
        c.get("ids_A"), c.get("current_resolution_A", opt.get("current_resolution_A")),
        c.get("current_noise_A", opt.get("current_noise_A")),
        max_unresolved_fraction=number(opt.get("max_unresolved_current_fraction", 0.05),
                                      "max_unresolved_current_fraction", nonnegative=True))
    return hysteresis, sweep_rate, leakage, resolution


def _add_transfer_quality(report, kind, summary):
    report["extracted"]["transfer_quality_" + kind] = summary
    identifiers = {
        "WRONG_ACCUMULATION_DIRECTION": "accumulation_direction",
        "CURRENT_POLARITY_INCONSISTENT": "current_polarity",
        "DRAIN_POLARITY_INCONSISTENT": "drain_polarity",
        "NONMONOTONIC_ACCUMULATION": "transfer_monotonicity",
        "LOCAL_TRANSCONDUCTANCE_UNSTABLE": "local_transconductance",
        "LOW_OR_UNDEFINED_R2": "fit_residual_quality",
        "FIT_WINDOW_SENSITIVE": "fit_window_sensitivity",
        "THRESHOLD_SENSITIVE": "threshold_sensitivity",
    }
    ancillary_prefixes = ("HYSTERESIS_", "SWEEP_RATE_", "LEAKAGE_", "CURRENT_RESOLUTION_")
    for item in summary["flags"]:
        if item["code"].startswith(ancillary_prefixes):
            continue
        name = identifiers.get(item["code"], item["code"].lower())
        add_check(report, "fet." + name + "_" + kind,
                  "FAIL" if item["severity"] == "UNRELIABLE" else "WARN",
                  item["evidence"], {"code": item["code"], "regime": kind},
                  target="extraction_validity")
    for name in ("fit_window_sensitivity", "threshold_sensitivity"):
        result = summary[name]
        if result["status"] == "CAUTION":
            continue  # the corresponding flag above carries the warning
        add_check(report, "fet." + name + "_" + kind,
                  "OK" if result["status"] == "OK" else "NOTE",
                  result.get("note", result.get("reason", "Sensitivity assessment supplied.")),
                  result.get("max_relative_mu_change"), target="extraction_validity",
                  required=False)
    for name, result in summary["ancillary"].items():
        flag = {"UNRELIABLE": "FAIL", "CAUTION": "WARN"}.get(result.get("status"), result.get("status", "NOTE"))
        add_check(report, "fet." + name + "_" + kind, flag,
                  result.get("reason", result.get("result", "Ancillary evidence assessed.")),
                  result, target="measurement_reliability", required=False)


def _fit_uncertainty(fit, scale=1.0):
    se = fit.get("mu_se")
    interval = (fit.get("ci95") or {}).get("mu")
    return {
        "status": "COMPLETE_WITHIN_SWEEP" if se is not None else "INCOMPLETE",
        "standard_uncertainty": None if se is None else float(scale * se),
        "ci95": None if interval is None else [float(scale * interval[0]), float(scale * interval[1])],
        "unit": "cm2_Vs", "coverage": "OLS within-sweep fit uncertainty only",
        "assumptions": fit.get("uncertainty_assumptions", []),
        "bootstrap": fit.get("bootstrap"),
    }


def assess_record(record):
    report = report_for(record, "fetcheck", VERSION,
                        "Zhang 2025 aelm.202400924 / Choi 2018 nmat5035")
    if not isinstance(record, dict):
        return _enrich(invalid(report, "record must be an object"), record)
    if record.get("schema_version") not in (None, "0.1.0", "0.2.0"):
        return _enrich(invalid(report, "unsupported input schema_version"), record)
    try:
        result = _assess(_normalise(record), report)
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError, np.linalg.LinAlgError) as exc:
        result = invalid(report, str(exc))
    return _enrich(result, record)


def _enrich(report, original_record):
    """Add independent reported-value and database-admission dimensions.

    These checks deliberately run after numerical extraction: an author value
    cannot alter the extracted estimate, and an invalid estimate cannot be
    rescued by agreement with the author-reported number.
    """
    from .reported import compare_reported_mobility
    from .admission import DIMENSION_FIELDS, assess_admission

    comparison_input = deepcopy(report.get("reported"))
    source = original_record.get("source", {}) if isinstance(original_record, dict) else {}
    # Synthetic forward anchors are implementation controls, not literature
    # evidence.  Their ground truth is explicitly comparable by construction.
    if (isinstance(comparison_input, dict) and
            comparison_input.get("value_cm2_Vs", comparison_input.get("mobility_cm2_Vs")) is not None and
            str(comparison_input.get("method", "")).strip().lower() in
            ("", "synthetic ground truth", "synthetic forward anchor") and
            str(source.get("type", "")).startswith("synthetic") and
            report.get("recommended_estimate_id")):
        selected = report["recommended_estimate_id"]
        comparison_input["comparable_estimate_id"] = selected
        comparison_input["method"] = {
            "fet.2p_effective": "2P_effective",
            "fet.2p_linear_apparent": "2P_linear",
            "fet.2p_saturation_apparent": "2P_saturation",
            "fet.4pp_hofstein": "4PP_Hofstein",
        }.get(selected, comparison_input.get("method"))
        comparison_input["conditions"] = deepcopy(report.get("conditions", {}))
    comparison = compare_reported_mobility(report, comparison_input)
    report["reported_value_assessment"] = comparison
    if comparison["status"] == "FAIL":
        add_check(report, "fet.reported_consistency", "WARN",
                  "Comparable author-reported and independently extracted values disagree; both are preserved.",
                  {"ratio": comparison.get("ratio"),
                   "relative_difference": comparison.get("relative_difference")},
                  target="reported_value_consistency")
    elif comparison["status"] == "NOT_EVALUABLE" and comparison.get("reported_value") is not None:
        add_check(report, "fet.reported_consistency", "WARN",
                  "A reported value exists but its method/conditions are not comparable; no ratio is calculated.",
                  comparison.get("reason_codes"), target="reported_value_consistency")
    elif comparison["status"] == "PASS":
        add_check(report, "fet.reported_consistency",
                  "NOTE" if comparison.get("review_required") else "OK",
                  "Comparable reported/extracted values are consistent within the stated policy; "
                  "uncertainty evidence remains incomplete." if comparison.get("review_required") else
                  "Comparable reported/extracted values are consistent within the stated policy.",
                  {"ratio": comparison.get("ratio"),
                   "relative_difference": comparison.get("relative_difference")},
                  target="reported_value_consistency", required=False)
    else:
        add_check(report, "fet.reported_consistency", "NOTE",
                  "No author-reported mobility comparison is applicable.",
                  target="reported_value_consistency", required=False)
    report = finish(report)
    admission = assess_admission(report, comparison)
    report["admission"] = admission
    for key in DIMENSION_FIELDS:
        report[key] = admission[key]
    return finish(report)


def _assess(r, report):
    d, m, opt, curves = (r[k] for k in ("device", "measurement", "options", "curves"))
    technique = m.get("technique")
    if technique is None:
        technique = "fet_4pp" if curves.get("transfer_4pp") else "fet_2p"
        add_check(report, "fet.technique", "NOTE", "Legacy record: technique inferred; supply it explicitly.")
    elif technique not in ("fet_2p", "fet_4pp"):
        report["applicability"] = "NOT_APPLICABLE"
        add_check(report, "fet.technique", "NOTE", "Unsupported technique: " + str(technique))
        return finish(report)
    # Validate supplied scalars even when another required field is absent.
    for key in ("L_cm", "W_cm", "Ci_F_cm2", "d4p_cm"):
        if d.get(key) is not None:
            d[key] = number(d[key], key, positive=True)
    if d.get("d4p_cm") and d.get("L_cm") and d["d4p_cm"] > d["L_cm"]:
        raise ValueError("probe distance cannot exceed channel length")
    if opt.get("vth_V") is not None:
        opt["vth_V"] = number(opt["vth_V"], "threshold_V")
    for key in ("temperature_K", "scan_rate_V_s"):
        if m.get(key) is not None:
            m[key] = number(m[key], key, positive=True)
    if m.get("vds_V") is not None:
        m["vds_V"] = number(m["vds_V"], "drain_V")
        if m["vds_V"] == 0:
            raise ValueError("drain_V cannot be zero for mobility extraction")
    gca = opt.get("gca_valid")
    if gca is not None and not isinstance(gca, bool):
        raise ValueError("gca_valid must be true/false")
    report["applicability"] = ("APPLICABLE" if gca is True else
                               "NOT_APPLICABLE" if gca is False else "UNKNOWN")
    add_check(report, "fet.gca", "OK" if gca is True else "NOTE",
              "GCA validity supplied by caller." if gca is not None else
              "Supply analysis_options.gca_valid with a defensible model justification.",
              gca, target="model_applicability")
    if gca is False:
        return finish(report)
    has_4pp = curves.get("transfer_4pp") is not None
    has_2p = any(curves.get(key) is not None for key in ("transfer_lin", "transfer_sat"))
    if ((technique == "fet_2p" and has_4pp) or
            (technique == "fet_4pp" and not has_4pp and has_2p)):
        add_check(report, "fet.technique_curve_identity", "FAIL",
                  "Declared technique and supplied curve type are inconsistent; no mobility is recommended.",
                  {"technique": technique, "has_2p": has_2p, "has_4pp": has_4pp},
                  target="extraction_validity")
        return finish(report)
    L, W, Ci = (d.get(k) for k in ("L_cm", "W_cm", "Ci_F_cm2"))
    available = any(curves.get(k) is not None for k in ("transfer_lin", "transfer_sat", "transfer_4pp"))
    report["completeness"] = "PARTIAL" if available else "NONE"
    add_check(report, "fet.curves", "OK" if available else "NOTE",
              "Transfer curves supplied." if available else "No transfer curves; reported values are unverified.")
    _check(report, diagnostics.r4_geometry_risk(L, W, None), "fet.geometry_risk")
    meta = {"L": L, "W": W, "Ci": Ci, "vds": m.get("vds_V"),
            "scan_rate": m.get("scan_rate_V_s"), "temperature": m.get("temperature_K"),
            "hysteresis_direction": m.get("hysteresis_direction"), "regime": m.get("regime")}
    _check(report, diagnostics.r6_reporting_completeness(meta), "fet.reporting")
    report["conditions"] = {
        "temperature_K": m.get("temperature_K"), "drain_V": m.get("vds_V"),
        "gate_V": opt.get("fit_range_4pp", opt.get("fit_range_lin")), "scan_rate_V_s": m.get("scan_rate_V_s"),
        "hysteresis_direction": m.get("hysteresis_direction"),
        "carrier_type": opt.get("carrier_type"),
    }
    if not available or any(v is None for v in (L, W, Ci)):
        report["input_validity"] = "MISSING"
        return finish(report)
    reported = r.get("reported") or {}
    as_reported = _alias(reported, "value_cm2_Vs", "mobility_cm2_Vs")
    if as_reported is not None:
        as_reported = number(as_reported, "reported mobility", nonnegative=True)
    mu_lin = mu_sat = None
    tol = number(opt.get("deep_linear_ratio", 0.05), "deep_linear_ratio", positive=True)
    if tol >= 1:
        raise ValueError("deep_linear_ratio must be <1")
    report["provenance"]["configuration"] = dict(opt)
    vth = opt.get("vth_V")
    carrier = opt.get("carrier_type")
    if carrier is not None and carrier not in ("hole", "electron"):
        raise ValueError("carrier_type must be hole/electron")
    for kind in ("lin", "sat"):
        c = curves.get("transfer_" + kind)
        if c is None:
            continue
        vg, ids = _curve(c, "transfer_" + kind)
        fr = _window(opt.get("fit_range_" + kind), vg, "fit_range_" + kind)
        if fr is None:
            add_check(report, "fet.fit_range_" + kind, "NOTE", "Explicit fit range required; no device-specific default.")
            continue
        mask = (vg >= fr[0]) & (vg <= fr[1])
        vds = number(c.get("vds_V", m.get("vds_V")), "curve drain_V")
        if vds == 0:
            raise ValueError("curve drain_V cannot be zero")
        if kind == "lin":
            if vth is None or carrier is None:
                add_check(report, "fet.deep_linear", "NOTE", "Threshold and carrier_type required to establish accumulation and the linear window.")
                continue
            ov = (vth - vg) if carrier == "hole" else (vg - vth)
            mask &= (ov > 0) & diagnostics.check_deep_linear(vg, vds, vth, tol)
            add_check(report, "fet.deep_linear", "OK" if np.any(mask) else "FAIL",
                      "Only accumulating points satisfying |VDS|/overdrive < configured ratio are used.",
                      tol, target="model_applicability")
        elif opt.get("saturation_valid") is not True:
            add_check(report, "fet.saturation_window", "NOTE", "Supply saturation_valid=true after checking the output characteristics.")
            continue
        if mask.sum() < 3:
            add_check(report, "fet.valid_points_" + kind, "NOTE", "Fewer than 3 points in the valid requested window.")
            continue
        v, i = vg[mask], ids[mask]
        actual = [float(min(v)), float(max(v))]
        n_bootstrap = number(opt.get("n_bootstrap", 0), "n_bootstrap", nonnegative=True)
        if int(n_bootstrap) != n_bootstrap:
            raise ValueError("n_bootstrap must be an integer")
        bootstrap_seed = number(opt.get("bootstrap_seed", 0), "bootstrap_seed", nonnegative=True)
        if int(bootstrap_seed) != bootstrap_seed:
            raise ValueError("bootstrap_seed must be an integer")
        quality = None
        if vth is not None and carrier is not None:
            ancillary = _ancillary_assessments(r, c, kind, opt, mask)
            quality, _ = transfer_quality.assess_transfer_quality(
                vg, ids, vth, carrier, fr,
                regime="linear" if kind == "lin" else "saturation",
                vds=vds, L=L, W=W, Ci=Ci,
                fit_window_ranges=opt.get("fit_window_ranges_V"),
                threshold_candidates=opt.get("threshold_candidates_V"),
                thresholds=opt.get("transfer_quality_thresholds"),
                hysteresis=ancillary[0], sweep_rate=ancillary[1],
                leakage=ancillary[2], current_resolution=ancillary[3],
                regime_mask=mask)
            _add_transfer_quality(report, kind, quality)
        else:
            add_check(report, "fet.curve_quality_" + kind, "NOTE",
                      "Threshold and carrier_type are required for signed accumulation diagnostics.",
                      target="extraction_validity", required=False)
        if kind == "lin":
            g = np.abs(i / vds)
            fit = mobility.fit_linear_regime(
                v, g, 1.0, L, W, Ci, actual, n_bootstrap=int(n_bootstrap),
                bootstrap_method=opt.get("bootstrap_method", "residual"),
                random_state=int(bootstrap_seed))
            report["extracted"]["fit_linear"] = fit
            mu_lin = float(fit["mu"])
            estimate(report, "fet.2p_linear_apparent", "mobility", mu_lin,
                     "cm2_Vs", "2P_linear_fit", eligible=False,
                     valid_window={"gate_V": actual, "drain_V": vds},
                     uncertainty=_fit_uncertainty(fit),
                     caveat="Apparent mobility; not a contact correction.", as_reported=as_reported)
            refs = opt.get("r_refs", actual)
            refs = _window(refs, v, "r_refs")
            rfactor = float(reliability.reliability_factor(v, g, fit["slope"], refs))
            if not np.isfinite(rfactor):
                raise ValueError("reliability factor undefined for this fit")
            effective = float(reliability.effective_mobility(mu_lin, rfactor))
            report["extracted"].update(mu_lin_fit=mu_lin, r_lin=rfactor,
                                       mu_eff_lin=effective, fit_r2_lin=fit["r2"],
                                       fit_range_lin=actual)
            _check(report, diagnostics.r1_reliability_factor(rfactor), "fet.reliability_factor")
            estimate(report, "fet.2p_effective", "effective_mobility", effective,
                     "cm2_Vs", "2P_linear_fit_x_reliability",
                     eligible=(quality is not None and quality["verdict"] != "UNRELIABLE"
                               and (c.get("ig_A") is None or ancillary[2]["status"] == "OK")),
                     assumptions=["GCA", "explicit accumulation and deep-linear window"],
                     valid_window={"gate_V": actual, "drain_V": vds},
                     uncertainty=_fit_uncertainty(fit, rfactor),
                     caveat="Reliability-adjusted effective mobility, not intrinsic or contact-corrected mobility.",
                     as_reported=as_reported)
            if opt.get("hump_window_V") is not None:
                window = number(opt["hump_window_V"], "hump_window_V", positive=True)
                _, mud = mobility.derivative_linear(vg, ids, vds, L, W, Ci)
                _check(report, diagnostics.r5_mobility_hump(vg, mud, vth, window), "fet.threshold_hump")
        else:
            fit = mobility.fit_saturation_regime(
                v, i, L, W, Ci, actual, n_bootstrap=int(n_bootstrap),
                bootstrap_method=opt.get("bootstrap_method", "residual"),
                random_state=int(bootstrap_seed))
            report["extracted"]["fit_saturation"] = fit
            mu_sat = float(fit["mu"])
            report["extracted"]["mu_sat_fit"] = mu_sat
            estimate(report, "fet.2p_saturation_apparent", "mobility", mu_sat,
                     "cm2_Vs", "2P_saturation_fit", eligible=False,
                     valid_window={"gate_V": actual, "drain_V": vds},
                     uncertainty=_fit_uncertainty(fit),
                     caveat="Apparent saturation mobility; not intrinsically corrected.", as_reported=as_reported)
    if mu_lin is not None and mu_sat is not None:
        _check(report, diagnostics.r2_lin_sat_consistency(mu_lin, mu_sat), "fet.linear_saturation_consistency")
    else:
        add_check(report, "fet.linear_saturation_consistency", "NOTE",
                  "Matched linear and saturation estimates were not both supplied.", required=False)
    # Optional multi-bias evidence must refer to matched sample/conditions.
    series = r.get("bias_series")
    if series is not None:
        series = _mapping(series, "bias_series")
        fields = np.asarray(series.get("field_V_mm"), dtype=float)
        mus = np.asarray(series.get("mobility_cm2_Vs"), dtype=float)
        if fields.ndim != 1 or fields.shape != mus.shape or not np.all(np.isfinite(fields)) or not np.all(np.isfinite(mus)) or np.any(mus < 0):
            raise ValueError("bias_series requires matching finite field/mobility arrays")
        _check(report, diagnostics.r3_vds_dependence(fields, mus), "fet.bias_dependence")
    else:
        add_check(report, "fet.bias_dependence", "NOTE",
                  "No matched multi-bias evidence; bias independence is not established.", required=False)
    c = curves.get("transfer_4pp")
    if c is not None:
        vg, ids, p1, p2 = _curve(c, "transfer_4pp", probes=True)
        if vth is None or not d.get("d4p_cm") or carrier is None:
            add_check(report, "fet.probe_window", "NOTE", "4PP needs threshold, probe distance and carrier_type.")
        else:
            vds = number(c.get("vds_V", m.get("vds_V")), "4PP drain_V")
            if vds == 0:
                raise ValueError("4PP drain_V cannot be zero")
            saturation = c.get("probe_saturation")
            probe_options = dict(opt)
            for key in ("current_sign_convention", "voltage_sign_convention", "source_potential_V"):
                declared = [container[key] for container in (c, m, opt)
                            if isinstance(container, dict) and container.get(key) is not None]
                if declared and any(value != declared[0] for value in declared[1:]):
                    raise ValueError("conflicting declarations for " + key)
                if declared:
                    probe_options[key] = declared[0]
            if saturation is not None:
                probe_options["probe_saturation"] = saturation
            quality = probe_quality.assess_probe_quality(
                vg, ids, p1, p2, vds, vth, L, W, Ci, d["d4p_cm"],
                carrier, probe_options)
            report["extracted"]["probe_quality"] = quality
            model_physics_failed = False
            for option_key, check_name, statement in (
                ("uniform_conductivity_valid", "uniform_conductivity",
                 "The uniform-channel conductivity assumption is explicitly contradicted by supplied structural/model evidence."),
                ("threshold_declaration_valid", "threshold_declaration",
                 "The declared threshold is explicitly known to be inconsistent with the generating/reference device state."),
                ("probe_shunting_valid", "probe_shunting",
                 "Available probe-geometry/FEM evidence contradicts the non-shunting point-probe approximation."),
            ):
                if opt.get(option_key) is False:
                    model_physics_failed = True
                    add_check(report, "fet.4pp_" + check_name, "FAIL", statement,
                              {"declared_option": option_key}, target="model_applicability")
            restored = quality["convention_restored_signed"]
            _, mu = mobility.hofstein_4pp(
                vg, restored["ids_A"], restored["vp1_V"], restored["vp2_V"],
                vth, d["d4p_cm"], W, Ci,
                min_overdrive=number(opt.get("min_overdrive_V", 0.0),
                                     "min_overdrive_V", nonnegative=True),
                min_probe_delta=number(opt.get("min_probe_delta_V", 1.0e-6),
                                       "min_probe_delta_V", nonnegative=True),
                current_sign=-1 if carrier == "hole" else 1)
            for item in quality["checks"]:
                if item["id"] in ("finite_input", "probe_saturation"):
                    continue
                item_value = item.get("value")
                if item.get("indices") is not None:
                    item_value = dict(item_value) if isinstance(item_value, dict) else {"result": item_value}
                    item_value["affected_indices"] = item["indices"]
                add_check(report, "fet.4pp_" + item["id"], item["flag"], item["detail"],
                          item_value,
                          target="uncertainty_assessment" if item["id"] == "uncertainty_precision"
                          else "extraction_validity", required=False)
            valid = np.asarray(quality["valid_mask"], dtype=bool)
            fr4 = _window(opt.get("fit_range_4pp"), vg, "fit_range_4pp")
            if fr4 is not None:
                valid &= (vg >= fr4[0]) & (vg <= fr4[1])
            if saturation is not None:
                satarr = np.asarray(saturation)
                if satarr.dtype != np.bool_ or satarr.shape != vg.shape:
                    raise ValueError("probe_saturation must be a boolean array matching VG")
                add_check(report, "fet.probe_saturation", "FAIL" if np.any(satarr) else "OK",
                          "Explicit probe-saturation evidence; flagged points excluded.", int(satarr.sum()))
            else:
                add_check(report, "fet.probe_saturation", "NOTE",
                          "No multi-bias saturation evidence; static local-overdrive checks alone cannot establish bias independence.")
            reference_failed = False
            if opt.get("pinchoff_field_V_mm") is not None:
                limit = number(opt["pinchoff_field_V_mm"], "pinchoff_field_V_mm", positive=True)
                field = abs(vds) / (L * 10.0)
                reference_failed = field >= limit
                add_check(report, "fet.reference_field", "WARN" if reference_failed else "OK",
                          "Caller-configured screening field; not a universal pinch-off threshold.", field)
                if reference_failed:
                    valid[:] = False
            min_points = quality["configuration"]["min_valid_points"]
            min_fraction = quality["configuration"]["min_valid_fraction"]
            population = np.asarray(quality["valid_population_mask"], dtype=bool)
            if fr4 is not None:
                population &= (vg >= fr4[0]) & (vg <= fr4[1])
            valid_fraction = float(valid.sum() / population.sum()) if np.any(population) else 0.0
            enough_valid = valid.sum() >= min_points and valid_fraction >= min_fraction
            detection_state = next((item.get("status") for item in quality["checks"]
                                    if item["id"] == "current_detection"), None)
            window_flag = ("OK" if enough_valid else
                           "NOTE" if detection_state == "below_detection_limit" else "FAIL")
            add_check(report, "fet.probe_window", window_flag,
                      "Technique identity, signed current/polarity/trend, local conductance, probe ordering, "
                      "resolution/SNR, valid count/fraction and stability are gated before recommendation.",
                      {"valid_points": int(valid.sum()), "total_points": int(len(vg)),
                       "population_points": int(population.sum()),
                       "valid_fraction": valid_fraction, "minimum_points": min_points,
                       "minimum_fraction": min_fraction,
                       "used_indices": [int(i) for i in np.flatnonzero(valid)]},
                      target="model_applicability")
            report["extracted"].update(mu_4pp_hofstein=mu.tolist(),
                                       valid_mask_4pp=valid.tolist(),
                                       computationally_calculable_4pp=quality["computationally_calculable"],
                                       scientifically_recommendable_4pp=False)
            leakage = _window_leakage(c, valid, opt)
            report["extracted"]["leakage_4pp"] = leakage
            add_check(report, "fet.leakage_4pp",
                      {"UNRELIABLE": "FAIL", "CAUTION": "WARN"}.get(
                          leakage["status"], leakage["status"]),
                      leakage.get("reason", leakage.get("result", "Gate leakage assessment")),
                      leakage, target="measurement_reliability", required=False)
            scientifically_recommendable = bool(
                (c.get("ig_A") is None or leakage["status"] == "OK") and
                quality["scientifically_recommendable"] and enough_valid and
                not reference_failed and not model_physics_failed)
            report["extracted"]["scientifically_recommendable_4pp"] = scientifically_recommendable
            diagnostic = (float(np.median(mu[valid])) if np.any(valid & np.isfinite(mu))
                          else quality["diagnostic_median_finite_cm2_Vs"])
            if diagnostic is not None:
                mu_best = float(diagnostic)
                point_uncertainty = quality["uncertainty"].get("mu_standard_uncertainty_cm2_Vs")
                uncertainty = {
                    "status": "COMPLETE_POINTWISE" if quality["uncertainty"]["complete"] else "INCOMPLETE",
                    "complete": quality["uncertainty"]["complete"],
                    "pointwise_standard_uncertainty": point_uncertainty,
                    "summary": "Median of valid pointwise Hofstein estimates; no independence between VG points is assumed.",
                    "pointwise_coverage": quality["uncertainty"]["coverage"],
                    "missing_inputs": quality["uncertainty"]["missing_inputs"],
                    "perturbation_stability": quality["perturbation_stability"],
                    "unit": "cm2_Vs",
                }
                supplied_sigma = opt.get("mobility_standard_uncertainty_cm2_Vs")
                if supplied_sigma is not None:
                    uncertainty["standard_uncertainty"] = number(
                        supplied_sigma, "mobility_standard_uncertainty_cm2_Vs", nonnegative=True)
                    uncertainty["summary_standard_uncertainty_source"] = "caller-supplied independent summary uncertainty"
                report["extracted"]["mu_4pp_hofstein_median"] = mu_best
                report["extracted"]["mu_4pp_hofstein_diagnostic"] = scientifically_recommendable is False
                estimate(report, "fet.4pp_hofstein",
                         "mobility" if scientifically_recommendable else "diagnostic_mobility_quotient",
                         mu_best, "cm2_Vs", "4PP_Hofstein", eligible=scientifically_recommendable,
                         assumptions=["GCA", "caller-supplied threshold", "local accumulation",
                                      "explicit sign conventions", "signed current/trend and conductance",
                                      "probe polarity/order", "valid count/fraction and stability gates"],
                         valid_window={"gate_V": vg[valid].tolist(), "drain_V": vds,
                                       "valid_mask": valid.tolist()},
                         uncertainty=uncertainty,
                         caveat=("Median over the stated valid window; no claim of universal intrinsic mobility."
                                 if scientifically_recommendable else
                                 "Diagnostic signed Hofstein quotient only; physical/quality gates failed and this is not a reliable or corrected mobility."),
                         as_reported=as_reported)
    report["completeness"] = "COMPLETE" if report["estimates"] and not any(
        c["required"] and c["flag"] == "NOTE" for c in report["checks"]) else "PARTIAL"
    return finish(report)
