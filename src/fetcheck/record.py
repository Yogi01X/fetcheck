"""Database-record-level API: assess one literature-extracted FET record.

This is the integration layer for literature-database pipelines: a record
(dict, see SCHEMA below) goes in, a structured reliability report (dict,
JSON-serialisable) comes out. The report carries both the extracted
quantities and the *corrected* mobility (effective mobility, Choi 2018),
plus machine-readable flags for use as database criteria.

Record schema (all keys optional except record_id and device geometry;
missing keys downgrade the corresponding checks to 'missing_input'):

    {
      "record_id": "smith2024_fig3a",
      "source":    {"doi": "...", "journal": "...", "year": 2024},
      "material":  "Cs0.15FA0.85SnI3",
      "device":    {"architecture": "BGBC", "L_cm": 1e-2, "W_cm": 0.1,
                    "Ci_F_cm2": 1.15e-8, "d4p_cm": null},
      "measurement": {"regime": "linear", "vds_V": -3.0,
                      "scan_rate_V_s": 5.0, "temperature_K": 295,
                      "hysteresis_direction": "clockwise"},
      "reported":  {"mobility_cm2_Vs": 5.5, "method": "2P_saturation"},
      "curves": {
        "transfer_lin": {"vg_V": [...], "ids_A": [...], "vds_V": -3.0},
        "transfer_sat": {"vg_V": [...], "ids_A": [...], "vds_V": -60.0},
        "transfer_4pp": {"vg_V": [...], "ids_A": [...],
                         "vp1_V": [...], "vp2_V": [...], "vds_V": -3.0}
      },
      "options": {"vth_V": 80.0, "fit_range_lin": [-40, 60],
                  "r_refs": [-40, 60]}
    }

Sweep branches must be pre-split by the extraction pipeline (one branch
per curve object). Signed data are used as supplied.
"""

from __future__ import annotations

import numpy as np

from . import mobility, reliability, diagnostics

__version__ = "0.1.0"

DEFAULT_FIT_RANGE_LIN = (-40.0, 60.0)
DEFAULT_FIT_RANGE_SAT = (20.0, 65.0)


def _get(record, *path, default=None):
    node = record
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return default
        node = node[key]
    return node


def _curve(record, name):
    c = _get(record, "curves", name)
    if not c or "vg_V" not in c or "ids_A" not in c:
        return None
    vg = np.asarray(c["vg_V"], dtype=float)
    ids = np.asarray(c["ids_A"], dtype=float)
    if vg.shape != ids.shape or vg.size < 5:
        return None
    return c, vg, ids


def assess_record(record: dict) -> dict:
    """Assess one literature FET record; return a JSON-ready report dict."""
    report = {"record_id": record.get("record_id", "UNKNOWN"),
              "source": record.get("source"),
              "package": {"name": "fetcheck", "version": __version__,
                          "framework": "Zhang 2025 aelm.202400924 / Choi 2018"},
              "extracted": {}, "checks": []}

    L = _get(record, "device", "L_cm")
    W = _get(record, "device", "W_cm")
    Ci = _get(record, "device", "Ci_F_cm2")
    geom_ok = all(v is not None for v in (L, W, Ci))
    vth = _get(record, "options", "vth_V")
    mu_reported = _get(record, "reported", "mobility_cm2_Vs")

    checks = []
    mu_lin = mu_sat = r_lin = None

    # ---- linear-regime transfer -------------------------------------------
    lin = _curve(record, "transfer_lin")
    if lin and geom_ok:
        c, vg, ids = lin
        vds = c.get("vds_V", _get(record, "measurement", "vds_V"))
        fit_range = tuple(_get(record, "options", "fit_range_lin",
                               default=DEFAULT_FIT_RANGE_LIN))
        with np.errstate(divide="ignore", invalid="ignore"):
            g = np.where(np.abs(ids) > 0, np.abs(ids / vds), 0.0)
        # fit conductance so the slope is dG/dVG, consistent with r
        fit = mobility.fit_linear_regime(vg, g, 1.0, L, W, Ci, fit_range)
        mu_lin = fit["mu"]
        r_refs = tuple(_get(record, "options", "r_refs",
                            default=fit_range))
        try:
            r_lin = reliability.reliability_factor(vg, g, fit["slope"], r_refs)
        except ValueError:
            r_lin = None
        mu_eff = reliability.effective_mobility(mu_lin, r_lin) if r_lin else None
        _, mu_der = mobility.derivative_linear(vg, ids, vds, L, W, Ci)
        report["extracted"].update(dict(
            mu_lin_fit=mu_lin, r_lin=r_lin, mu_eff_lin=mu_eff,
            fit_r2_lin=fit["r2"], fit_range_lin=list(fit_range)))
        checks.append(diagnostics.r1_reliability_factor(r_lin))
        if vth is not None:
            checks.append(diagnostics.r5_mobility_hump(vg, mu_der, vth))

    # ---- saturation-regime transfer ----------------------------------------
    sat = _curve(record, "transfer_sat")
    if sat and geom_ok:
        c, vg, ids = sat
        fit_range = tuple(_get(record, "options", "fit_range_sat",
                               default=DEFAULT_FIT_RANGE_SAT))
        fit = mobility.fit_saturation_regime(vg, ids, L, W, Ci, fit_range)
        mu_sat = fit["mu"]
        report["extracted"].update(dict(
            mu_sat_fit=mu_sat, fit_r2_sat=fit["r2"],
            fit_range_sat=list(fit_range)))

    checks.append(diagnostics.r2_lin_sat_consistency(mu_lin, mu_sat))

    # ---- 4PP transfer (gold standard, if present) ---------------------------
    fpp = _curve(record, "transfer_4pp")
    d4p = _get(record, "device", "d4p_cm")
    if fpp and geom_ok and d4p and vth is not None:
        c, vg, ids = fpp
        if "vp1_V" in c and "vp2_V" in c:
            _, mu_hof = mobility.hofstein_4pp(vg, ids, c["vp1_V"], c["vp2_V"],
                                              vth, d4p, W, Ci)
            report["extracted"]["mu_4pp_hofstein_median"] = float(
                np.nanmedian(mu_hof))

    # ---- geometry / reporting checks ---------------------------------------
    checks.append(diagnostics.r4_geometry_risk(L, W, mu_reported or mu_lin))
    meta = dict(_get(record, "device", default={}) or {})
    meta.update(_get(record, "measurement", default={}) or {})
    meta = {"L": L, "W": W, "Ci": Ci,
            "vds": meta.get("vds_V"), "scan_rate": meta.get("scan_rate_V_s"),
            "temperature": meta.get("temperature_K"),
            "hysteresis_direction": meta.get("hysteresis_direction"),
            "regime": meta.get("regime")}
    checks.append(diagnostics.r6_reporting_completeness(meta))

    summary = diagnostics.summarise(checks)
    report["checks"] = summary.pop("checks")
    report["verdict"] = summary["verdict"]
    report["n_fail"] = summary["n_fail"]
    report["n_warn"] = summary["n_warn"]

    # ---- corrected value for the database (shared schema, Sec. 5) ----------
    mu_best = report["extracted"].get("mu_4pp_hofstein_median")
    method = "4PP_Hofstein"
    if mu_best is None:
        mu_best = report["extracted"].get("mu_eff_lin")
        method = "2P_linear_fit_x_reliability"
    if mu_best is None and mu_reported is not None:
        mu_best = mu_reported
        method = "as_reported_unverified"
    if mu_best is None:
        report["corrected"] = None
    else:
        report["corrected"] = {
            "quantity": "mobility",
            "value": mu_best,
            "unit": "cm2_Vs",
            "method": method,
            "as_reported": mu_reported,
            "caveat": "2P values are apparent; prefer mu_eff (r-corrected) "
                      "or 4PP Hofstein when available",
        }
    return report
