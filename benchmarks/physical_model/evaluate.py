"""Evaluate independent physical-model records through FETCheck assess_record.

Only this evaluation layer imports FETCheck.  Truth generation remains in
``forward.py``/``generate.py`` and never calls an inverse mobility function.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np

if __package__ in (None, ""):
    # Direct execution: python benchmarks/physical_model/evaluate.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from physical_model.generate import (CASES, SEEDS, build_replicate,
                                          case_seeds, record_id_filename,
                                          write_record)
else:
    from .generate import (CASES, SEEDS, build_replicate, case_seeds,
                           record_id_filename, write_record)


def _finite_or_none(value):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def score_report(record, context, report):
    """Compute metrics from one report without changing the assessor output.

    A false acceptance is scientific, not merely a verdict string mismatch:
    an eligible recommended mobility exists although the known generating
    physics/input declaration is inadmissible.  A false rejection is the
    converse for an admissible case.  This intentionally catches an eligible
    recommendation for nonuniform conductivity even when data-only checks are
    unable to identify the violation.
    """
    selected = report.get("corrected")
    selected_id = report.get("recommended_estimate_id")
    has_eligible_recommendation = bool(
        selected is not None and selected_id and selected.get("eligible") is True)
    admissible = bool(context["scientifically_admissible"])
    estimate = _finite_or_none(selected.get("value")) if selected else None

    valid_mask = report.get("extracted", {}).get("valid_mask_4pp")
    truth = np.asarray(context["truth_pointwise"], dtype=float)
    if valid_mask is not None and len(valid_mask) == len(truth) and any(valid_mask):
        reference = float(np.median(truth[np.asarray(valid_mask, dtype=bool)]))
    else:
        reference = float(np.median(truth))
    bias = None if estimate is None else estimate - reference
    relative = None if bias is None or reference == 0 else abs(bias) / abs(reference)
    signed_relative = None if bias is None or reference == 0 else bias / abs(reference)

    coverage = {"status": "NOT_AVAILABLE", "covered": 0, "evaluated": 0,
                "coverage": None,
                "definition": "Nominal 95% pointwise intervals mu_Hofstein +/- 1.96*propagated one-sigma; evaluated only where sigma > 0."}
    if selected_id == "fet.4pp_hofstein" and valid_mask is not None:
        extracted = report.get("extracted", {})
        mu = np.asarray(extracted.get("mu_4pp_hofstein", []), dtype=float)
        mask = np.asarray(valid_mask, dtype=bool)
        uncertainty = selected.get("uncertainty", {})
        sigma_raw = uncertainty.get("pointwise_standard_uncertainty")
        if sigma_raw is not None and len(mu) == len(truth) == len(mask):
            sigma = np.asarray(sigma_raw, dtype=float)
            usable = mask & np.isfinite(mu) & np.isfinite(sigma) & (sigma > 0)
            if np.any(usable):
                # Tiny root-finding roundoff must not determine interval coverage.
                tolerance = 1e-10 * np.maximum(1.0, np.abs(truth[usable]))
                covered = (np.abs(mu[usable] - truth[usable])
                           <= 1.96 * sigma[usable] + tolerance)
                n = int(usable.sum())
                coverage.update(status="EVALUABLE", covered=int(covered.sum()),
                                evaluated=n, coverage=float(covered.mean()))

    admission = report.get("admission", {})
    return {
        "record_id": record["record_id"], "seed": context.get("seed"),
        "label": context.get("label"),
        "scientifically_admissible": admissible,
        "inadmissibility_reason": context.get("inadmissibility_reason"),
        "input_validity": report.get("input_validity"),
        "verdict": report.get("verdict"),
        "database_eligibility": admission.get("database_eligibility",
                                               report.get("database_eligibility")),
        "recommended_estimate_id": selected_id,
        "has_eligible_recommendation": has_eligible_recommendation,
        "estimated_mobility_cm2_Vs": estimate,
        "reference_mobility_cm2_Vs": reference,
        "mobility_bias_cm2_Vs": bias,
        "relative_error": relative,
        "signed_relative_error": signed_relative,
        "false_acceptance": bool((not admissible) and has_eligible_recommendation),
        "false_rejection": bool(admissible and not has_eligible_recommendation),
        "database_false_acceptance": bool(
            (not admissible) and admission.get("database_eligibility") == "ACCEPTED"),
        "uncertainty_coverage": coverage,
        "n_fail": report.get("n_fail"), "n_warn": report.get("n_warn"),
        "failed_check_ids": [c.get("id") for c in report.get("checks", [])
                             if c.get("flag") == "FAIL"],
        "warning_check_ids": [c.get("id") for c in report.get("checks", [])
                              if c.get("flag") == "WARN"],
    }


def aggregate_scores(scores):
    """Aggregate replicate metrics with explicit counts and null handling."""
    valid = [s for s in scores if s["estimated_mobility_cm2_Vs"] is not None]
    biases = np.asarray([s["mobility_bias_cm2_Vs"] for s in valid], dtype=float)
    relatives = np.asarray([s["relative_error"] for s in valid], dtype=float)
    estimates = np.asarray([s["estimated_mobility_cm2_Vs"] for s in valid], dtype=float)
    references = np.asarray([s["reference_mobility_cm2_Vs"] for s in valid], dtype=float)
    covered = sum(s["uncertainty_coverage"]["covered"] for s in scores)
    evaluated = sum(s["uncertainty_coverage"]["evaluated"] for s in scores)
    false_accepts = sum(s["false_acceptance"] for s in scores)
    false_rejects = sum(s["false_rejection"] for s in scores)
    return {
        "n_replicates": len(scores), "n_estimates": len(valid),
        "mobility_bias_cm2_Vs": float(biases.mean()) if biases.size else None,
        "mean_mobility_bias_cm2_Vs": float(biases.mean()) if biases.size else None,
        "median_mobility_bias_cm2_Vs": float(np.median(biases)) if biases.size else None,
        "mean_estimated_mobility_cm2_Vs": float(estimates.mean()) if estimates.size else None,
        "mean_reference_mobility_cm2_Vs": float(references.mean()) if references.size else None,
        "relative_error": float(relatives.mean()) if relatives.size else None,
        "mean_relative_error": float(relatives.mean()) if relatives.size else None,
        "median_relative_error": float(np.median(relatives)) if relatives.size else None,
        "max_relative_error": float(relatives.max()) if relatives.size else None,
        "rmse_mobility_cm2_Vs": float(np.sqrt(np.mean(biases**2))) if biases.size else None,
        "false_acceptance_count": int(false_accepts),
        "false_acceptance_rate": float(false_accepts / len(scores)) if scores else None,
        "false_rejection_count": int(false_rejects),
        "false_rejection_rate": float(false_rejects / len(scores)) if scores else None,
        "database_false_acceptance_count": int(sum(s["database_false_acceptance"] for s in scores)),
        "uncertainty_coverage": {
            "status": "EVALUABLE" if evaluated else "NOT_AVAILABLE",
            "covered": int(covered), "evaluated": int(evaluated),
            "coverage": float(covered / evaluated) if evaluated else None,
        },
        "verdicts": {name: sum(s["verdict"] == name for s in scores)
                     for name in sorted({s["verdict"] for s in scores})},
        "database_eligibility": {
            name: sum(s["database_eligibility"] == name for s in scores)
            for name in sorted({s["database_eligibility"] for s in scores})},
    }


SENSITIVITIES = (
    {"parameter": "mu0", "case": "constant_mobility_no_contact",
     "values": [1.0, 2.0, 4.0]},
    {"parameter": "rc_ohm", "case": "constant_contact_resistance",
     "values": [0.0, 30000.0, 100000.0]},
    {"parameter": "rc_gate_ohm", "case": "gate_dependent_contact_resistance",
     "values": [0.0, 150000.0, 300000.0]},
    {"parameter": "alpha", "case": "gate_dependent_intrinsic_mobility",
     "values": [0.0, 0.8, 1.6]},
    {"parameter": "vth_shift_V", "case": "threshold_voltage_shift",
     "values": [-10.0, -5.0, 0.0]},
    {"parameter": "analysis_threshold_offset_V", "case": "constant_mobility_no_contact",
     "values": [-1.0, 0.0, 1.0]},
    {"parameter": "current_noise_A", "case": "gaussian_current_noise",
     "values": [1.0e-9, 3.0e-9, 6.0e-9]},
    {"parameter": "probe_voltage_noise_V", "case": "voltage_measurement_noise",
     "values": [2.0e-5, 5.0e-5, 1.0e-4]},
    {"parameter": "probe_position_sigma_cm", "case": "probe_position_uncertainty",
     "values": [5.0e-5, 2.0e-4, 4.0e-4]},
    {"parameter": "probe_voltage_resolution_V", "case": "finite_voltage_resolution",
     "values": [5.0e-5, 2.0e-4, 5.0e-4]},
    {"parameter": "nonuniform_outer_mobility", "case": "nonuniform_channel_conductivity",
     "values": [0.8, 1.2, 2.0]},
)


def _label(parameter, value):
    return parameter + "_" + ("%g" % value).replace("-", "m").replace(".", "p")


def run_benchmark(output_path, records_dir, case_names=None, include_sensitivity=True):
    """Run all selected cases and write deterministic strict JSON outputs."""
    from fetcheck import __version__ as fetcheck_version
    from fetcheck import assess_record

    output_path, records_dir = Path(output_path), Path(records_dir)
    selected_cases = list(case_names or CASES)
    unknown = set(selected_cases) - set(CASES)
    if unknown:
        raise KeyError("unknown cases: " + ", ".join(sorted(unknown)))
    case_results = []
    for case_name in selected_cases:
        scores = []
        for seed in case_seeds(case_name):
            record, context = build_replicate(case_name, seed=seed)
            suffix = "deterministic" if seed is None else "seed_" + str(seed)
            write_record(record, records_dir / record_id_filename(case_name, suffix))
            report = assess_record(record)
            scores.append(score_report(record, context, report))
        case_results.append({
            "case": case_name, "description": CASES[case_name]["description"],
            "scientifically_admissible": CASES[case_name].get("scientifically_admissible", True),
            "inadmissibility_reason": CASES[case_name].get("inadmissibility_reason"),
            "seeds": list(case_seeds(case_name)),
            "aggregate": aggregate_scores(scores), "replicates": scores,
        })

    sensitivity_results = []
    if include_sensitivity:
        for spec in SENSITIVITIES:
            if spec["case"] not in selected_cases:
                continue
            variants = []
            for value in spec["values"]:
                label = _label(spec["parameter"], value)
                scores = []
                for seed in case_seeds(spec["case"]):
                    record, context = build_replicate(
                        spec["case"], seed=seed,
                        overrides={spec["parameter"]: value}, label=label)
                    suffix = label + "__" + ("deterministic" if seed is None else "seed_" + str(seed))
                    write_record(record, records_dir / record_id_filename(spec["case"], suffix))
                    scores.append(score_report(record, context, assess_record(record)))
                variants.append({"value": value, "label": label,
                                 "aggregate": aggregate_scores(scores),
                                 "replicates": scores})
            sensitivity_results.append({"parameter": spec["parameter"],
                                        "case": spec["case"], "variants": variants})

    result = {
        "schema": "fetcheck.physical_model_scores.v1",
        "classification": "SYNTHETIC PHYSICAL-MODEL TESTS ONLY; NOT EXPERIMENTAL LITERATURE EVIDENCE",
        "fetcheck_version": fetcheck_version,
        "generator": "Independent analytic/numerical forward GCA; no inverse fitting functions used for truth.",
        "fixed_seeds": list(SEEDS),
        "definitions": {
            "ground_truth": "Uniform case: analytic local mu(U), median on the assessor-valid grid. Nonuniform case: exact actual probe-region harmonic mobility as a numerical reference only; uniform inverse physics remains inadmissible.",
            "scientific_admissibility": "Assigned from known generative physics and correctness of declared metadata, before assessment. Nonuniform conductivity and deliberately wrong declared VTH are inadmissible.",
            "mobility_bias": "recommended mobility minus analytic/numerical reference, cm2/(V s)",
            "relative_error": "absolute mobility bias divided by absolute reference mobility",
            "false_acceptance": "Known scientifically inadmissible replicate with an eligible recommended mobility; independent of whether a data-only verdict can detect the violation.",
            "false_rejection": "Known scientifically admissible replicate without an eligible recommended mobility.",
            "database_false_acceptance": "Known inadmissible replicate whose database_eligibility is exactly ACCEPTED; reported separately from recommendation-level false acceptance.",
            "uncertainty_coverage": "Fraction of valid pointwise estimates with positive propagated sigma whose analytic truth lies within +/-1.96 sigma; no claim for zero/unknown sigma.",
            "sensitivity": "One-at-a-time parameter changes with all other physics and fixed seeds held constant.",
        },
        "cases": case_results,
        "sensitivity": sensitivity_results,
        "limitations": [
            "Synthetic GCA tests establish implementation behaviour only; they are not experimental validation.",
            "Deep-linear, single-branch, p-type, time-independent devices with no hysteresis or leakage are generated.",
            "The nonuniform case is a deliberate model violation; agreement with a harmonic reference does not make the uniform model admissible.",
            "First-order pointwise uncertainty coverage is not a confidence guarantee for the median or for unmodelled systematics.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True,
                                      allow_nan=False) + "\n", encoding="utf-8")
    return result


def main(argv=None):
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=root / "evaluation" / "physical_model_scores.json")
    parser.add_argument("--records-dir", type=Path,
                        default=Path(__file__).resolve().parent / "records")
    parser.add_argument("--cases", help="Optional comma-separated case subset")
    parser.add_argument("--skip-sensitivity", action="store_true")
    args = parser.parse_args(argv)
    cases = args.cases.split(",") if args.cases else None
    result = run_benchmark(args.output, args.records_dir, cases,
                           include_sensitivity=not args.skip_sensitivity)
    print("Wrote %d physical-model cases and %d sensitivity studies to %s" %
          (len(result["cases"]), len(result["sensitivity"]), args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
