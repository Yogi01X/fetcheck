"""Deterministic synthetic FETCheck record generation and instrument layers.

The channel/contact layer is imported from the independent ``forward`` module.
Noise is added only after that layer.  Quantisation is a separate final layer.
Ground-truth values are analytic local mobilities or exact harmonic mobility
moments; no FETCheck inverse/fitting function is imported here.
"""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import numpy as np

from .forward import Geometry, forward_transfer

SEEDS = (104729, 130363, 155921, 194471, 224737)
GEOMETRY = Geometry()
VDS_V = -0.5
BASE_PARAMETERS = {
    "mu0": 2.0,
    "alpha": 0.0,
    "rc_ohm": 0.0,
    "rc_gate_ohm": 0.0,
    "rc_gate_scale_V": 40.0,
}

# A position-dependent conductivity profile is intentionally a known violation
# of the uniform-channel model.  Values are mobilities in cm2/(V s).
NONUNIFORM_PROFILE = ((0.025, 0.8), (0.075, 3.2), (0.10, 0.8))

CASES = {
    "constant_mobility_no_contact": {
        "description": "Constant mobility, RC=0, exact uniform GCA.",
        "parameters": {}, "stochastic": False,
    },
    "constant_contact_resistance": {
        "description": "Constant mobility with 30 kohm total contact resistance.",
        "parameters": {"rc_ohm": 30000.0}, "stochastic": False,
    },
    "gate_dependent_contact_resistance": {
        "description": "Exponentially gate-dependent total contact resistance.",
        "parameters": {"rc_gate_ohm": 150000.0, "rc_gate_scale_V": 35.0},
        "stochastic": False,
    },
    "gate_dependent_intrinsic_mobility": {
        "description": "Linear local mobility law mu(U)=mu0*(1+0.8*U/50 V).",
        "parameters": {"alpha": 0.8}, "stochastic": False,
    },
    "threshold_voltage_shift": {
        "description": "Physical VTH shifted by -7.5 V and correctly declared.",
        "parameters": {"vth_shift_V": -7.5}, "stochastic": False,
    },
    "gaussian_current_noise": {
        "description": "Independent zero-mean additive Gaussian IDS noise.",
        "parameters": {"current_noise_A": 3.0e-9}, "stochastic": True,
    },
    "voltage_measurement_noise": {
        "description": "Independent zero-mean Gaussian VP1 and VP2 noise.",
        "parameters": {"probe_voltage_noise_V": 5.0e-5}, "stochastic": True,
    },
    "probe_position_uncertainty": {
        "description": "Per-replicate independent Gaussian actual probe offsets; nominal D4P is reported.",
        "parameters": {"probe_position_sigma_cm": 2.0e-4}, "stochastic": True,
    },
    "finite_voltage_resolution": {
        "description": "Final-layer VP1/VP2 rounding with seeded quantiser phase.",
        "parameters": {"probe_voltage_resolution_V": 2.0e-4}, "stochastic": True,
    },
    "mixed_contact_channel_effects": {
        "description": "Gate-dependent contact resistance and intrinsic mobility together.",
        "parameters": {"rc_ohm": 20000.0, "rc_gate_ohm": 100000.0,
                       "rc_gate_scale_V": 35.0, "alpha": 0.6},
        "stochastic": False,
    },
    "nonuniform_channel_conductivity": {
        "description": "Piecewise position-dependent conductivity; uniform inverse model is inadmissible.",
        "parameters": {"profile": NONUNIFORM_PROFILE}, "stochastic": False,
        "scientifically_admissible": False,
        "inadmissibility_reason": "Known nonuniform channel conductivity violates the uniform-channel mobility assumption even if data-only checks pass.",
    },
}


def _rng(case_name, seed, stream):
    """Stable independent streams without Python's salted hash()."""
    if seed is None:
        return np.random.default_rng(0)
    stream_id = {"current": 11, "voltage": 23, "position": 37,
                 "quantisation": 53}[stream]
    case_offset = sum((i + 1) * ord(c) for i, c in enumerate(case_name)) % 100000
    return np.random.default_rng(int(seed) + stream_id * 1000003 + case_offset)


def apply_instrument_noise(physical, parameters, case_name, seed, probe_positions):
    """Add Gaussian current/voltage noise to copies of pristine arrays."""
    result = {key: deepcopy(value) for key, value in physical.items()}
    ids = np.asarray(physical["ids_A"], dtype=float)
    vp1 = np.asarray(physical["vp1_V"], dtype=float)
    vp2 = np.asarray(physical["vp2_V"], dtype=float)
    sigma_i = float(parameters.get("current_noise_A", 0.0))
    sigma_v = float(parameters.get("probe_voltage_noise_V", 0.0))
    if sigma_i:
        ids = ids + _rng(case_name, seed, "current").normal(0.0, sigma_i, ids.size)
    if sigma_v:
        rng = _rng(case_name, seed, "voltage")
        vp1 = vp1 + rng.normal(0.0, sigma_v, vp1.size)
        vp2 = vp2 + rng.normal(0.0, sigma_v, vp2.size)
    result.update(ids_A=ids.tolist(), vp1_V=vp1.tolist(), vp2_V=vp2.tolist())
    return result


def apply_quantisation(noisy, parameters, case_name, seed):
    """Round probe voltages after noise, with a fixed-seed phase per probe."""
    result = {key: deepcopy(value) for key, value in noisy.items()}
    step = float(parameters.get("probe_voltage_resolution_V", 0.0))
    if step:
        rng = _rng(case_name, seed, "quantisation")
        for key in ("vp1_V", "vp2_V"):
            phase = float(rng.uniform(-0.5, 0.5))
            values = np.asarray(noisy[key], dtype=float) / step
            result[key] = (step * (np.floor(values + 0.5 + phase) - phase)).tolist()
    return result


def _actual_probe_positions(parameters, case_name, seed):
    sigma = float(parameters.get("probe_position_sigma_cm", 0.0))
    nominal = np.array([(GEOMETRY.length_cm + GEOMETRY.probe_distance_cm) / 2,
                        (GEOMETRY.length_cm - GEOMETRY.probe_distance_cm) / 2])
    if not sigma:
        return nominal, np.zeros(2)
    offsets = _rng(case_name, seed, "position").normal(0.0, sigma, 2)
    return nominal + offsets, offsets


def build_replicate(case_name, seed=None, overrides=None, label=None):
    """Build one valid FETCheck record plus separately held scoring context.

    ``overrides`` supports one-at-a-time sensitivity studies.  The special
    ``analysis_threshold_offset_V`` changes only declared VTH and is therefore
    explicitly marked scientifically inadmissible when nonzero.
    """
    if case_name not in CASES:
        raise KeyError("unknown physical-model case: " + case_name)
    spec = CASES[case_name]
    parameters = deepcopy(BASE_PARAMETERS)
    parameters.update(deepcopy(spec["parameters"]))
    parameters.update(deepcopy(overrides or {}))
    if "nonuniform_outer_mobility" in parameters:
        outer = float(parameters.pop("nonuniform_outer_mobility"))
        parameters["profile"] = ((0.025, outer), (0.075, 3.2), (0.10, outer))
    positions, offsets = _actual_probe_positions(parameters, case_name, seed)
    vth = float(parameters.get("vth_shift_V", 0.0))
    overdrive = np.arange(20.0, 80.0 + 0.1, 2.0)
    vg = vth - overdrive
    forward_keys = {key: value for key, value in parameters.items() if key in {
        "mu0", "alpha", "rc_ohm", "rc_gate_ohm", "rc_gate_scale_V", "profile"}}
    physical = forward_transfer(
        vg, vth, VDS_V, GEOMETRY, probe_positions_cm=positions, **forward_keys)
    noisy = apply_instrument_noise(physical, parameters, case_name, seed, positions)
    measured = apply_quantisation(noisy, parameters, case_name, seed)

    analysis_offset = float(parameters.get("analysis_threshold_offset_V", 0.0))
    declared_vth = vth + analysis_offset
    fit_range = [float(np.min(vg)), float(np.max(vg))]
    current_sigma = float(parameters.get("current_noise_A", 0.0))
    voltage_sigma = float(parameters.get("probe_voltage_noise_V", 0.0))
    voltage_step = float(parameters.get("probe_voltage_resolution_V", 0.0))
    spacing_sigma = float(np.sqrt(2.0) * parameters.get("probe_position_sigma_cm", 0.0))
    deterministic = not spec["stochastic"] and seed is None
    options = {
        "gca_valid": True,
        "carrier_type": "hole",
        "threshold_V": declared_vth,
        "fit_range_4pp": fit_range,
        "min_overdrive_V": 5.0,
        "min_probe_delta_V": 1.0e-9,
        "probe_voltage_resolution_V": [voltage_step, voltage_step],
        "probe_voltage_noise_V": [voltage_sigma, voltage_sigma],
        "current_resolution_A": 0.0,
        "current_noise_A": current_sigma,
        "threshold_uncertainty_V": abs(analysis_offset),
        "probe_spacing_uncertainty_cm": spacing_sigma,
        "probe_input_resistance_ohm": 1.0e12,
        "model_evidence": "Synthetic forward GCA construction; applicability assigned from generative physics, not inferred from curve smoothness.",
    }
    if not spec.get("scientifically_admissible", True):
        options["uniform_conductivity_valid"] = False
    if analysis_offset:
        options["threshold_declaration_valid"] = False
    if deterministic:
        # Exact mathematical synthetic anchors have no stochastic summary
        # uncertainty.  This is not a claim about an experimental measurement.
        options["mobility_standard_uncertainty_cm2_Vs"] = 0.0
    reference = float(np.median(physical["truth_mobility_cm2_Vs"]))
    suffix = "deterministic" if seed is None else "seed_" + str(seed)
    if label:
        suffix = str(label) + "__" + suffix
    record = {
        "schema_version": "0.2.0",
        "record_id": "pm_" + case_name + "__" + suffix,
        "source": {
            "type": "synthetic_physical_model",
            "generator": "benchmarks.physical_model independent forward GCA v1",
            "location": "benchmarks/physical_model/records/" + record_id_filename(case_name, suffix),
            "evidence_class": "SYNTHETIC PHYSICAL-MODEL TEST; NOT EXPERIMENTAL LITERATURE",
        },
        "device": {
            "geometry": {"channel_length_cm": GEOMETRY.length_cm,
                         "channel_width_cm": GEOMETRY.width_cm},
            "gate_capacitance_F_cm2": GEOMETRY.capacitance_F_cm2,
            "probe_distance_cm": GEOMETRY.probe_distance_cm,
        },
        "measurement": {
            "technique": "fet_4pp", "bias": {"drain_V": VDS_V},
            "regime": "linear", "temperature_K": 295.0,
            "scan_rate_V_s": 1.0, "hysteresis_direction": "none by synthetic construction",
        },
        "reported": {
            "quantity": "mobility", "value_cm2_Vs": reference,
            "unit": "cm2_Vs", "method": "synthetic ground truth",
            "standard_uncertainty_cm2_Vs": 0.0 if deterministic else None,
        },
        "curves": {"transfer_4pp": {
            "vg_V": measured["vg_V"], "ids_A": measured["ids_A"],
            "vp1_V": measured["vp1_V"], "vp2_V": measured["vp2_V"],
            "vds_V": VDS_V,
            "probe_saturation": [False] * len(vg),
        }},
        "analysis_options": options,
        "benchmark": {
            "classification": "synthetic physical-model test; separate from experimental literature",
            "case": case_name, "seed": seed, "parameters": parameters,
            "actual_probe_offsets_cm": offsets.tolist(),
            "layers": {
                "contact_channel": "forward.py exact GCA moment plus forward bisection",
                "instrument_noise": "additive independent Gaussian IDS/VP noise after channel/contact solution",
                "quantisation": "separate final VP1/VP2 rounding with fixed-seed phase",
            },
            "pristine_truth_mobility_cm2_Vs": physical["truth_mobility_cm2_Vs"],
            "whole_channel_harmonic_mobility_cm2_Vs": physical["whole_channel_harmonic_mobility_cm2_Vs"],
        },
    }
    scientifically_admissible = spec.get("scientifically_admissible", True) and analysis_offset == 0.0
    reason = spec.get("inadmissibility_reason") if not spec.get("scientifically_admissible", True) else None
    if analysis_offset:
        reason = "Declared threshold differs from the known generating threshold; input model is deliberately mis-specified."
    context = {
        "case": case_name, "seed": seed, "label": label,
        "scientifically_admissible": bool(scientifically_admissible),
        "inadmissibility_reason": reason,
        "truth_pointwise": physical["truth_mobility_cm2_Vs"],
        "truth_whole_channel": physical["whole_channel_harmonic_mobility_cm2_Vs"],
        "description": spec["description"],
        "parameters": parameters,
        "deterministic": deterministic,
    }
    return record, context


def record_id_filename(case_name, suffix):
    return case_name + "__" + suffix + ".json"


def case_seeds(case_name):
    return (None,) if not CASES[case_name]["stochastic"] else SEEDS


def write_record(record, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")
