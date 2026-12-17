"""Focused tests for the independent synthetic physical-model benchmark."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if not os.environ.get("OECHECK_TEST_INSTALLED"):
    sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "benchmarks"))

from physical_model import forward, generate, evaluate  # noqa: E402
from fetcheck import assess_record, mobility  # noqa: E402


REQUIRED_CASES = {
    "constant_mobility_no_contact", "constant_contact_resistance",
    "gate_dependent_contact_resistance", "gate_dependent_intrinsic_mobility",
    "threshold_voltage_shift", "gaussian_current_noise",
    "voltage_measurement_noise", "probe_position_uncertainty",
    "finite_voltage_resolution", "mixed_contact_channel_effects",
    "nonuniform_channel_conductivity",
}


def test_constant_forward_analytic_current_and_probe_anchor():
    g = forward.GEOMETRY if hasattr(forward, "GEOMETRY") else forward.Geometry()
    U, vds, mu0 = 40.0, 0.5, 2.0
    moment = mu0 * (U * vds - 0.5 * vds**2)
    expected_j = g.width_cm * g.capacitance_F_cm2 * moment / g.length_cm
    vch, current, rc = forward.solve_channel_drop(U, vds, g, mu0=mu0)
    assert vch == vds
    assert rc == 0.0
    assert np.isclose(current, expected_j, rtol=2e-13, atol=0)
    assert np.isclose(forward.charge_moment(U, vds, mu0), moment, rtol=1e-15)
    for x in (0.02, 0.08):
        numerical = forward.probe_drop(U, current, x, g, mu0=mu0)
        analytic = forward.constant_probe_drop_analytic(U, current, x, g, mu0)
        assert np.isclose(numerical, analytic, rtol=2e-12, atol=2e-13)


def test_constant_contact_forward_matches_independent_quadratic():
    g = forward.Geometry()
    U, vds, mu0, rc = 50.0, 0.5, 2.0, 30000.0
    k = g.width_cm * g.capacitance_F_cm2 / g.length_cm
    a = k * mu0 * rc
    # -a*Vch^2/2 + (1+a*U)*Vch - |VDS| = 0
    roots = np.roots([-0.5 * a, 1.0 + a * U, -vds])
    physical = [float(np.real(root)) for root in roots
                if abs(np.imag(root)) < 1e-12 and 0 <= np.real(root) <= vds]
    assert len(physical) == 1
    expected_vch = physical[0]
    expected_j = k * mu0 * (U * expected_vch - 0.5 * expected_vch**2)
    vch, current, solved_rc = forward.solve_channel_drop(
        U, vds, g, mu0=mu0, rc_ohm=rc)
    assert solved_rc == rc
    assert np.isclose(vch, expected_vch, rtol=2e-12, atol=1e-14)
    assert np.isclose(current, expected_j, rtol=2e-12, atol=1e-18)
    assert np.isclose(vch + rc * current, vds, atol=2e-13)


def test_gate_mobility_and_nonuniform_harmonic_truth():
    point = forward.forward_point(50.0, 0.5, mu0=2.0, alpha=0.8)
    assert np.isclose(point["truth_mobility_cm2_Vs"], 2.0 * 1.8, rtol=1e-15)
    profile = ((0.025, 0.8), (0.075, 3.2), (0.10, 0.8))
    point = forward.forward_point(50.0, 0.5, profile=profile)
    a_probe = 0.005 / 0.8 + 0.05 / 3.2 + 0.005 / 0.8
    a_whole = 0.05 / 0.8 + 0.05 / 3.2
    assert np.isclose(point["truth_mobility_cm2_Vs"], 0.06 / a_probe, rtol=2e-12)
    assert np.isclose(point["whole_channel_harmonic_mobility_cm2_Vs"],
                      0.10 / a_whole, rtol=2e-12)


def test_truth_generation_is_independent_of_inverse_functions(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("inverse/fitting function called during truth generation")

    monkeypatch.setattr(mobility, "hofstein_4pp", forbidden)
    monkeypatch.setattr(mobility, "fit_linear_regime", forbidden)
    monkeypatch.setattr(mobility, "fit_saturation_regime", forbidden)
    record, context = generate.build_replicate("gate_dependent_intrinsic_mobility")
    assert record["curves"]["transfer_4pp"]["ids_A"]
    assert context["truth_pointwise"][15] == 2.0 * 1.8
    for module in (forward, generate):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "from fetcheck" not in source and "import fetcheck" not in source
        assert "hofstein_4pp(" not in source
        assert "fit_linear_regime(" not in source


def test_case_coverage_fixed_seeds_and_record_determinism():
    assert REQUIRED_CASES == set(generate.CASES)
    assert len(generate.SEEDS) >= 3
    for name in ("gaussian_current_noise", "voltage_measurement_noise",
                 "probe_position_uncertainty", "finite_voltage_resolution"):
        assert generate.case_seeds(name) == generate.SEEDS
    first, _ = generate.build_replicate("gaussian_current_noise", seed=104729)
    second, _ = generate.build_replicate("gaussian_current_noise", seed=104729)
    other, _ = generate.build_replicate("gaussian_current_noise", seed=130363)
    assert first == second
    assert first["curves"]["transfer_4pp"]["ids_A"] != other["curves"]["transfer_4pp"]["ids_A"]
    assert first["source"]["type"].startswith("synthetic")
    assert "NOT EXPERIMENTAL LITERATURE" in first["source"]["evidence_class"]


def test_generated_record_is_valid_for_public_assessor():
    record, context = generate.build_replicate("constant_mobility_no_contact")
    report = assess_record(record)
    assert report["input_validity"] == "VALID", report.get("errors")
    assert report["verdict"] != "INVALID DATA"
    score = evaluate.score_report(record, context, report)
    if score["estimated_mobility_cm2_Vs"] is not None:
        assert score["relative_error"] < 1e-8
        assert np.isclose(score["mobility_bias_cm2_Vs"],
                          score["estimated_mobility_cm2_Vs"]
                          - score["reference_mobility_cm2_Vs"])


def test_deterministic_benchmark_output(tmp_path):
    kwargs = dict(case_names=["constant_mobility_no_contact"],
                  include_sensitivity=False)
    first_path = tmp_path / "first.json"
    second_path = tmp_path / "second.json"
    evaluate.run_benchmark(first_path, tmp_path / "records_first", **kwargs)
    evaluate.run_benchmark(second_path, tmp_path / "records_second", **kwargs)
    assert first_path.read_bytes() == second_path.read_bytes()
    result = json.loads(first_path.read_text(encoding="utf-8"))
    assert result["classification"].startswith("SYNTHETIC")
    assert result["cases"][0]["aggregate"]["n_replicates"] == 1


def _fake_score_context(admissible=False):
    record = {"record_id": "synthetic_metric_test"}
    context = {"scientifically_admissible": admissible,
               "inadmissibility_reason": "known test violation" if not admissible else None,
               "truth_pointwise": [2.0, 2.0, 2.0], "seed": None, "label": None}
    report = {
        "input_validity": "VALID", "verdict": "PASS", "n_fail": 0, "n_warn": 0,
        "checks": [], "admission": {"database_eligibility": "ACCEPTED"},
        "recommended_estimate_id": "fet.4pp_hofstein",
        "corrected": {"value": 2.1, "eligible": True,
                      "uncertainty": {"pointwise_standard_uncertainty": [0.1, 0.1, 0.1]}},
        "extracted": {"valid_mask_4pp": [True, True, True],
                      "mu_4pp_hofstein": [2.0, 2.3, 2.0]},
    }
    return record, context, report


def test_metric_algebra_false_acceptance_and_coverage_consistency():
    record, context, report = _fake_score_context(admissible=False)
    score = evaluate.score_report(record, context, report)
    assert np.isclose(score["mobility_bias_cm2_Vs"], 0.1)
    assert np.isclose(score["relative_error"], 0.05)
    assert np.isclose(score["signed_relative_error"], 0.05)
    assert score["false_acceptance"] and not score["false_rejection"]
    assert score["database_false_acceptance"]
    assert score["uncertainty_coverage"]["covered"] == 2
    assert score["uncertainty_coverage"]["evaluated"] == 3
    assert np.isclose(score["uncertainty_coverage"]["coverage"], 2 / 3)
    aggregate = evaluate.aggregate_scores([score, score])
    assert aggregate["n_estimates"] == 2
    assert aggregate["false_acceptance_count"] == 2
    assert aggregate["false_acceptance_rate"] == 1.0
    assert aggregate["uncertainty_coverage"]["covered"] == 4
    assert aggregate["uncertainty_coverage"]["evaluated"] == 6
    assert np.isclose(aggregate["uncertainty_coverage"]["coverage"], 2 / 3)
    assert np.isclose(aggregate["rmse_mobility_cm2_Vs"], 0.1)
