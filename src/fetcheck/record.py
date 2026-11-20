"""FET record adapter for OECheck 0.2. Pure record -> report; never edits input."""
from __future__ import annotations

from copy import deepcopy
import numpy as np

from . import mobility, reliability, diagnostics
from ._report import report_for, add_check, estimate, finish, invalid, number

VERSION = "0.2.0"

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
    opt = _mapping(r.get("options"), "options")
    new = _mapping(r.get("analysis_options"), "analysis_options")
    names = {"threshold_V": "vth_V", "fit_range_V": "fit_range_lin",
             "r_refs_V": "r_refs", "fit_range_saturation_V": "fit_range_sat"}
    for key, val in new.items():
        target = names.get(key, key)
        if target in opt and opt[target] != val:
            raise ValueError("conflicting analysis option aliases: " + target)
        opt[target] = val
    r["options"] = opt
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

def assess_record(record):
    report = report_for(record, "fetcheck", VERSION,
                        "Zhang 2025 aelm.202400924 / Choi 2018 nmat5035")
    if not isinstance(record, dict):
        return invalid(report, "record must be an object")
    if record.get("schema_version") not in (None, "0.1.0", "0.2.0"):
        return invalid(report, "unsupported input schema_version")
    try:
        return _assess(_normalise(record), report)
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError, np.linalg.LinAlgError) as exc:
        return invalid(report, str(exc))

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
        if kind == "lin":
            g = np.abs(i / vds)
            fit = mobility.fit_linear_regime(v, g, 1.0, L, W, Ci, actual)
            mu_lin = float(fit["mu"])
            estimate(report, "fet.2p_linear_apparent", "mobility", mu_lin,
                     "cm2_Vs", "2P_linear_fit", eligible=False,
                     valid_window={"gate_V": actual, "drain_V": vds},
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
                     assumptions=["GCA", "explicit accumulation and deep-linear window"],
                     valid_window={"gate_V": actual, "drain_V": vds},
                     caveat="Reliability-adjusted effective mobility, not intrinsic or contact-corrected mobility.",
                     as_reported=as_reported)
            if opt.get("hump_window_V") is not None:
                window = number(opt["hump_window_V"], "hump_window_V", positive=True)
                _, mud = mobility.derivative_linear(vg, ids, vds, L, W, Ci)
                _check(report, diagnostics.r5_mobility_hump(vg, mud, vth, window), "fet.threshold_hump")
        else:
            fit = mobility.fit_saturation_regime(v, i, L, W, Ci, actual)
            mu_sat = float(fit["mu"])
            report["extracted"]["mu_sat_fit"] = mu_sat
            estimate(report, "fet.2p_saturation_apparent", "mobility", mu_sat,
                     "cm2_Vs", "2P_saturation_fit", eligible=False,
                     valid_window={"gate_V": actual, "drain_V": vds},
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
            ov = (vth - vg) if carrier == "hole" else (vg - vth)
            sign = -1 if carrier == "hole" else 1
            p1mag, p2mag = sign * p1, sign * p2
            # Probes must lie between the external source and drain potentials.
            valid = ((ov > 0) & (p1mag >= 0) & (p2mag >= 0)
                     & (p1mag <= abs(vds)) & (p2mag <= abs(vds))
                     & (np.maximum(p1mag, p2mag) < ov)
                     & (np.abs(p1 - p2) > 0))
            min_ov = number(opt.get("min_overdrive_V", 0.0), "min_overdrive_V", nonnegative=True)
            _, mu = mobility.hofstein_4pp(vg, ids, p1, p2, vth, d["d4p_cm"], W, Ci,
                                         min_overdrive=min_ov)
            valid &= np.isfinite(mu) & (mu >= 0)
            saturation = c.get("probe_saturation")
            if saturation is not None:
                satarr = np.asarray(saturation)
                if satarr.dtype != np.bool_ or satarr.shape != vg.shape:
                    raise ValueError("probe_saturation must be a boolean array matching VG")
                valid &= ~satarr
                add_check(report, "fet.probe_saturation", "FAIL" if np.any(satarr) else "OK",
                          "Explicit probe-saturation evidence; flagged points excluded.", int(satarr.sum()))
            else:
                add_check(report, "fet.probe_saturation", "NOTE",
                          "No multi-bias saturation evidence; static local-overdrive checks alone cannot establish bias independence.")
            if opt.get("pinchoff_field_V_mm") is not None:
                limit = number(opt["pinchoff_field_V_mm"], "pinchoff_field_V_mm", positive=True)
                field = abs(vds) / (L * 10.0)
                add_check(report, "fet.reference_field", "WARN" if field >= limit else "OK",
                          "Caller-configured screening field; not a universal pinch-off threshold.", field)
                if field >= limit:
                    valid[:] = False
            add_check(report, "fet.probe_window", "OK" if valid.sum() >= 3 else "FAIL",
                      "Local accumulation, probe potentials and finite positive denominator checked.",
                      {"valid_points": int(valid.sum()), "total_points": int(len(vg))},
                      target="model_applicability")
            if valid.sum() >= 3:
                mu_best = float(np.median(mu[valid]))
                report["extracted"].update(mu_4pp_hofstein_median=mu_best,
                                           mu_4pp_hofstein=mu.tolist(),
                                           valid_mask_4pp=valid.tolist())
                estimate(report, "fet.4pp_hofstein", "mobility", mu_best,
                         "cm2_Vs", "4PP_Hofstein",
                         assumptions=["GCA", "caller-supplied threshold", "local accumulation"],
                         valid_window={"gate_V": vg[valid].tolist(), "drain_V": vds,
                                       "valid_mask": valid.tolist()},
                         caveat="Median over the stated valid window; no claim of universal intrinsic mobility.",
                         as_reported=as_reported)
    report["completeness"] = "COMPLETE" if report["estimates"] and not any(
        c["required"] and c["flag"] == "NOTE" for c in report["checks"]) else "PARTIAL"
    return finish(report)
