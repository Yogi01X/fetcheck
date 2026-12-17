"""Contract tests for the solver-independent, non-numerical FEM interface."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fetcheck.fem_interface import build_fem_request, validate_fem_request  # noqa: E402

SCHEMA = json.loads(
    (ROOT / "src/fetcheck/schemas/fem_request.schema.json").read_text(encoding="utf-8")
)


def complete_request():
    """Synthetic geometry only: no solver output or literature measurement."""
    return {
        "schema_version": "1.0.0",
        "record_id": "synthetic-fem-contract",
        "units": {
            "length": "cm",
            "potential": "V",
            "gate_capacitance": "F_cm^-2",
            "conductivity": "S_cm^-1",
            "resistance": "ohm",
            "specific_contact_resistance": "ohm_cm2",
        },
        "channel": {"length_cm": 0.1, "width_cm": 0.08, "thickness_cm": 2.0e-5},
        "electrodes": {
            "source": {
                "position_cm": {"x": 0.005, "y": 0.04},
                "size_cm": {"length": 0.01, "width": 0.08},
            },
            "drain": {
                "position_cm": {"x": 0.095, "y": 0.04},
                "size_cm": {"length": 0.01, "width": 0.08},
            },
        },
        "probes": {
            # FETCheck convention: VP1 drain-side, VP2 source-side.
            "vp1": {
                "position_cm": {"x": 0.07, "y": 0.04},
                "width_cm": 0.002,
                "length_cm": 0.08,
            },
            "vp2": {
                "position_cm": {"x": 0.03, "y": 0.04},
                "width_cm": 0.002,
                "length_cm": 0.08,
            },
            "separation_cm": 0.04,
        },
        "conductivity_anisotropy": {
            "in_plane_S_cm": 1.0e-2,
            "out_of_plane_S_cm": 1.0e-3,
        },
        "gate": {"capacitance_F_cm2": 1.15e-8, "threshold_V": 0.0},
        "bias": {"source_V": 0.0, "drain_V": -1.0, "gate_V": -20.0},
        "contacts": {
            "source_resistance_ohm": 10.0,
            "drain_specific_resistance_ohm_cm2": 1.0e-4,
        },
    }


def assert_valid_everywhere(request):
    validate_fem_request(request)
    Draft202012Validator(SCHEMA).validate(request)
    # Strict JSON: finite native values, no NaN/Infinity extension.
    assert json.loads(json.dumps(request, allow_nan=False)) == request


def test_valid_complete_request_and_builder_readiness():
    request = complete_request()
    assert_valid_everywhere(request)
    record = {"record_id": "synthetic-fem-contract", "fem": deepcopy(request)}
    original = deepcopy(record)
    built = build_fem_request(record)
    assert built["ready"] is True
    assert built["missing_fields"] == []
    assert built["validation_errors"] == []
    assert built["request"] == request
    assert record == original  # the adapter never edits its input


def test_incomplete_record_maps_known_fields_and_reports_missing():
    record = {
        "record_id": "legacy-incomplete",
        "device": {
            "geometry": {"channel_length_cm": 0.06, "channel_width_cm": 0.012},
            "gate_capacitance_F_cm2": 1.15e-8,
            "probe_distance_cm": 0.054,
        },
        "measurement": {"bias": {"drain_V": -0.3}},
        "analysis_options": {"threshold_V": 0.0},
    }
    built = build_fem_request(record)
    assert built["ready"] is False
    assert built["request"]["channel"]["length_cm"] == 0.06
    assert built["request"]["channel"]["width_cm"] == 0.012
    assert built["request"]["gate"] == {
        "capacitance_F_cm2": 1.15e-8, "threshold_V": 0.0
    }
    assert built["request"]["probes"]["separation_cm"] == 0.054
    assert built["request"]["bias"]["drain_V"] == -0.3
    for path in (
        "channel.thickness_cm",
        "electrodes.source.position_cm.x",
        "probes.vp1.width_cm",
        "probes.vp2.position_cm.x",
        "conductivity_anisotropy.in_plane_S_cm",
        "bias.gate_V",
        "bias.source_V",
    ):
        assert path in built["missing_fields"]
    assert "channel.length_cm" not in built["missing_fields"]
    # A transfer VG array is deliberately not promoted to one FEM bias point.
    assert "gate_V" not in built["request"]["bias"]


def test_overlapping_probes_fail_physical_validation():
    request = complete_request()
    request["probes"]["vp1"]["position_cm"]["x"] = 0.0305
    request["probes"]["separation_cm"] = 0.0005
    with pytest.raises(ValueError, match="overlap"):
        validate_fem_request(request)
    # JSON Schema alone cannot express this cross-field geometry condition.
    Draft202012Validator(SCHEMA).validate(request)


def test_invalid_anisotropy_rejected_by_python_and_schema():
    for bad_value in (0.0, -1.0, True, float("nan")):
        request = complete_request()
        request["conductivity_anisotropy"]["out_of_plane_S_cm"] = bad_value
        with pytest.raises(ValueError, match="out_of_plane_S_cm"):
            validate_fem_request(request)
        if bad_value is not True and bad_value == bad_value:
            assert not Draft202012Validator(SCHEMA).is_valid(request)


def test_invalid_units_rejected_without_conversion():
    request = complete_request()
    request["units"]["length"] = "um"
    with pytest.raises(ValueError, match="units.length"):
        validate_fem_request(request)
    assert not Draft202012Validator(SCHEMA).is_valid(request)


def test_separation_order_and_bounds_are_cross_checked():
    request = complete_request()
    request["probes"]["separation_cm"] = 0.03
    with pytest.raises(ValueError, match="must equal"):
        validate_fem_request(request)

    request = complete_request()
    request["probes"]["vp1"]["position_cm"]["x"] = 0.02
    request["probes"]["vp2"]["position_cm"]["x"] = 0.03
    request["probes"]["separation_cm"] = 0.01
    with pytest.raises(ValueError, match="VP1-drain/VP2-source order"):
        validate_fem_request(request)

    request = complete_request()
    request["channel"]["thickness_cm"] = 0.0
    with pytest.raises(ValueError, match="thickness_cm must be > 0"):
        validate_fem_request(request)


def test_schema_and_python_reject_unknown_and_invalid_contact_fields():
    Draft202012Validator.check_schema(SCHEMA)
    request = complete_request()
    request["solver_result"] = {"shunting_factor": 1.0}
    with pytest.raises(ValueError, match="not an allowed field"):
        validate_fem_request(request)
    assert not Draft202012Validator(SCHEMA).is_valid(request)

    request = complete_request()
    request["contacts"]["source_resistance_ohm"] = -1.0
    with pytest.raises(ValueError, match="source_resistance_ohm"):
        validate_fem_request(request)
    assert not Draft202012Validator(SCHEMA).is_valid(request)
