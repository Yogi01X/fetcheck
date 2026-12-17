"""Solver-independent request contract for a future gated-4PP FEM study.

This module only constructs and validates JSON-friendly input.  It does not
mesh a device, call a solver, calculate a correction, or ingest a solver result.
Canonical units are deliberately fixed so that no implicit unit conversion or
coordinate guessing occurs.  See docs/FOUR_PROBE_MODEL.md for the scientific
scope and the separate, prospective result-ingestion contract.
"""
from __future__ import annotations

from copy import deepcopy
import math
from numbers import Real
from typing import Any, Dict, List, Optional


FEM_REQUEST_SCHEMA_VERSION = "1.0.0"

CANONICAL_UNITS = {
    "length": "cm",
    "potential": "V",
    "gate_capacitance": "F_cm^-2",
    "conductivity": "S_cm^-1",
    "resistance": "ohm",
    "specific_contact_resistance": "ohm_cm2",
}

_MISSING = object()

# Paths are part of the public readiness report.  Contacts are optional.
_REQUIRED_LEAVES = (
    "schema_version",
    "record_id",
    "units.length",
    "units.potential",
    "units.gate_capacitance",
    "units.conductivity",
    "units.resistance",
    "units.specific_contact_resistance",
    "channel.length_cm",
    "channel.width_cm",
    "channel.thickness_cm",
    "electrodes.source.position_cm.x",
    "electrodes.source.position_cm.y",
    "electrodes.source.size_cm.length",
    "electrodes.source.size_cm.width",
    "electrodes.drain.position_cm.x",
    "electrodes.drain.position_cm.y",
    "electrodes.drain.size_cm.length",
    "electrodes.drain.size_cm.width",
    "probes.vp1.position_cm.x",
    "probes.vp1.position_cm.y",
    "probes.vp1.width_cm",
    "probes.vp1.length_cm",
    "probes.vp2.position_cm.x",
    "probes.vp2.position_cm.y",
    "probes.vp2.width_cm",
    "probes.vp2.length_cm",
    "probes.separation_cm",
    "conductivity_anisotropy.in_plane_S_cm",
    "conductivity_anisotropy.out_of_plane_S_cm",
    "gate.capacitance_F_cm2",
    "gate.threshold_V",
    "bias.source_V",
    "bias.drain_V",
    "bias.gate_V",
)

_POSITIVE_FIELDS = frozenset({
    "channel.length_cm", "channel.width_cm", "channel.thickness_cm",
    "electrodes.source.size_cm.length", "electrodes.source.size_cm.width",
    "electrodes.drain.size_cm.length", "electrodes.drain.size_cm.width",
    "probes.vp1.width_cm", "probes.vp1.length_cm",
    "probes.vp2.width_cm", "probes.vp2.length_cm",
    "probes.separation_cm",
    "conductivity_anisotropy.in_plane_S_cm",
    "conductivity_anisotropy.out_of_plane_S_cm",
    "gate.capacitance_F_cm2",
})

_NUMERIC_FIELDS = frozenset(
    path for path in _REQUIRED_LEAVES
    if path.startswith(("channel.", "electrodes.", "probes.",
                        "conductivity_anisotropy.", "gate.", "bias."))
) | frozenset({
    "contacts.source_resistance_ohm", "contacts.drain_resistance_ohm",
    "contacts.source_specific_resistance_ohm_cm2",
    "contacts.drain_specific_resistance_ohm_cm2",
})

_NONNEGATIVE_FIELDS = frozenset({
    "contacts.source_resistance_ohm", "contacts.drain_resistance_ohm",
    "contacts.source_specific_resistance_ohm_cm2",
    "contacts.drain_specific_resistance_ohm_cm2",
})

# required keys, optional keys; every object rejects additional properties.
_OBJECT_SPECS = {
    "": (("schema_version", "record_id", "units", "channel", "electrodes",
           "probes", "conductivity_anisotropy", "gate", "bias"),
         ("contacts",)),
    "units": (tuple(CANONICAL_UNITS), ()),
    "channel": (("length_cm", "width_cm", "thickness_cm"), ()),
    "electrodes": (("source", "drain"), ()),
    "electrodes.source": (("position_cm", "size_cm"), ()),
    "electrodes.drain": (("position_cm", "size_cm"), ()),
    "electrodes.source.position_cm": (("x", "y"), ()),
    "electrodes.drain.position_cm": (("x", "y"), ()),
    "electrodes.source.size_cm": (("length", "width"), ()),
    "electrodes.drain.size_cm": (("length", "width"), ()),
    "probes": (("vp1", "vp2", "separation_cm"), ()),
    "probes.vp1": (("position_cm", "width_cm", "length_cm"), ()),
    "probes.vp2": (("position_cm", "width_cm", "length_cm"), ()),
    "probes.vp1.position_cm": (("x", "y"), ()),
    "probes.vp2.position_cm": (("x", "y"), ()),
    "conductivity_anisotropy": (("in_plane_S_cm", "out_of_plane_S_cm"), ()),
    "gate": (("capacitance_F_cm2", "threshold_V"), ()),
    "bias": (("source_V", "drain_V", "gate_V"), ()),
    "contacts": ((), ("source_resistance_ohm", "drain_resistance_ohm",
                       "source_specific_resistance_ohm_cm2",
                       "drain_specific_resistance_ohm_cm2")),
}


def _at(obj: Any, path: str) -> Any:
    value = obj
    for part in path.split(".") if path else ():
        if not isinstance(value, dict) or part not in value:
            return _MISSING
        value = value[part]
    return value


def _put_if_absent(obj: Dict[str, Any], path: str, value: Any) -> None:
    """Fill a missing/null value, without overwriting an explicit FEM value."""
    if value is None:
        return
    parts = path.split(".")
    target = obj
    for part in parts[:-1]:
        existing = target.get(part)
        if existing is None:
            existing = {}
            target[part] = existing
        if not isinstance(existing, dict):
            return  # validation reports the malformed parent
        target = existing
    if target.get(parts[-1]) is None:
        target[parts[-1]] = deepcopy(value)


def _first(*values: Any) -> Any:
    return next((value for value in values if value is not None), None)


def _finite_number(value: Any) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(float(value))


def _number(request: Dict[str, Any], path: str) -> Optional[float]:
    value = _at(request, path)
    return float(value) if _finite_number(value) else None


def _rectangle(request: Dict[str, Any], prefix: str, probe: bool = False):
    x = _number(request, prefix + ".position_cm.x")
    y = _number(request, prefix + ".position_cm.y")
    if probe:
        x_size = _number(request, prefix + ".width_cm")
        y_size = _number(request, prefix + ".length_cm")
    else:
        x_size = _number(request, prefix + ".size_cm.length")
        y_size = _number(request, prefix + ".size_cm.width")
    if any(value is None or value <= 0 for value in (x_size, y_size)) or x is None or y is None:
        return None
    return (x - x_size / 2, x + x_size / 2,
            y - y_size / 2, y + y_size / 2)


def _validation_errors(request: Any) -> List[str]:
    """Return deterministic structural and physical errors without raising."""
    if not isinstance(request, dict):
        return ["request must be an object"]
    errors: List[str] = []

    for path, (required, optional) in _OBJECT_SPECS.items():
        obj = _at(request, path)
        if obj is _MISSING or obj is None:
            if path == "" or _at(request, path.rsplit(".", 1)[0]) is not _MISSING:
                if path and path.split(".")[-1] in _OBJECT_SPECS.get(
                        path.rsplit(".", 1)[0], ((), ()))[0]:
                    errors.append(path + " is required")
            continue
        if not isinstance(obj, dict):
            errors.append((path or "request") + " must be an object")
            continue
        allowed = set(required) | set(optional)
        for key in obj:
            if key not in allowed:
                errors.append((path + "." if path else "") + str(key) +
                              " is not an allowed field")
        for key in required:
            if key not in obj or obj[key] is None:
                errors.append((path + "." if path else "") + key + " is required")

    version = _at(request, "schema_version")
    if version is not _MISSING and version != FEM_REQUEST_SCHEMA_VERSION:
        errors.append("schema_version must equal " + FEM_REQUEST_SCHEMA_VERSION)
    record_id = _at(request, "record_id")
    if record_id is not _MISSING and record_id is not None:
        if not isinstance(record_id, str) or not record_id.strip():
            errors.append("record_id must be a non-empty string")

    units = _at(request, "units")
    if isinstance(units, dict):
        for key, expected in CANONICAL_UNITS.items():
            value = units.get(key, _MISSING)
            if value is not _MISSING and value != expected:
                errors.append("units.%s must be %r; implicit conversion is not supported" %
                              (key, expected))

    for path in sorted(_NUMERIC_FIELDS):
        value = _at(request, path)
        if value is _MISSING or value is None:
            continue
        if not _finite_number(value):
            errors.append(path + " must be a finite JSON number (not a boolean)")
            continue
        number = float(value)
        if path in _POSITIVE_FIELDS and number <= 0:
            errors.append(path + " must be > 0")
        if path in _NONNEGATIVE_FIELDS and number < 0:
            errors.append(path + " must be >= 0")

    contacts = _at(request, "contacts")
    if isinstance(contacts, dict) and not contacts:
        errors.append("contacts must contain at least one contact property when supplied")

    length = _number(request, "channel.length_cm")
    width = _number(request, "channel.width_cm")
    source = _rectangle(request, "electrodes.source")
    drain = _rectangle(request, "electrodes.drain")
    vp1 = _rectangle(request, "probes.vp1", probe=True)
    vp2 = _rectangle(request, "probes.vp2", probe=True)

    if length is not None and length > 0 and width is not None and width > 0:
        for name, rectangle in (("electrodes.source", source),
                                ("electrodes.drain", drain),
                                ("probes.vp1", vp1), ("probes.vp2", vp2)):
            if rectangle is not None:
                xmin, xmax, ymin, ymax = rectangle
                if xmin < 0 or xmax > length or ymin < 0 or ymax > width:
                    errors.append(name + " must lie within the channel footprint")

    if source is not None and drain is not None and source[1] >= drain[0]:
        errors.append("electrodes.source must be entirely left of electrodes.drain")

    # Existing FETCheck convention: VP1 is drain-side and VP2 is source-side.
    if vp1 is not None and vp2 is not None and vp2[1] >= vp1[0]:
        errors.append("probes.vp1 and probes.vp2 overlap or are not in VP1-drain/VP2-source order")
    if source is not None and vp2 is not None and vp2[0] <= source[1]:
        errors.append("probes.vp2 must not overlap electrodes.source")
    if drain is not None and vp1 is not None and vp1[1] >= drain[0]:
        errors.append("probes.vp1 must not overlap electrodes.drain")

    p1x = _number(request, "probes.vp1.position_cm.x")
    p2x = _number(request, "probes.vp2.position_cm.x")
    separation = _number(request, "probes.separation_cm")
    if p1x is not None and p2x is not None and separation is not None and separation > 0:
        measured = p1x - p2x
        if not math.isclose(measured, separation, rel_tol=1e-9, abs_tol=1e-12):
            errors.append("probes.separation_cm must equal vp1.position_cm.x - vp2.position_cm.x")

    source_v = _number(request, "bias.source_V")
    drain_v = _number(request, "bias.drain_V")
    if source_v is not None and drain_v is not None and source_v == drain_v:
        errors.append("bias.drain_V must differ from bias.source_V for a biased-device solve")

    return errors


def validate_fem_request(request: Dict[str, Any]) -> None:
    """Validate structure, canonical units, physical bounds, and geometry order.

    The channel occupies ``0 <= x <= length_cm`` and ``0 <= y <= width_cm``.
    Positions are rectangle centres; all sizes are full extents.  Source must be
    left of drain, and VP1/VP2 retain FETCheck's drain-side/source-side meaning.
    A successful call returns ``None``.  All detected problems are raised
    together as ``ValueError``.  Validation is not a FEM result or a reliability
    assessment and says nothing about mesh convergence.
    """
    errors = _validation_errors(request)
    if errors:
        raise ValueError("Invalid FEM request:\n- " + "\n- ".join(errors))


def build_fem_request(record: Dict[str, Any]) -> Dict[str, Any]:
    """Build a prospective FEM request and report input readiness.

    Existing canonical record fields populate dimensions, capacitance, threshold,
    probe separation, and scalar biases.  Structural inputs not represented by
    the current record schema can be supplied under ``record["fem"]`` using the
    request shape documented in ``schemas/fem_request.schema.json``.  Explicit
    FEM values take precedence.  No missing physical value is guessed.

    Returns a new dictionary with keys ``request``, ``ready``,
    ``missing_fields``, and ``validation_errors``.  ``ready`` is true only when
    there are no missing required fields and ``validate_fem_request`` would
    succeed.  Readiness means only that an external solve could be configured;
    it is not scientific acceptance.  The input record is never modified.
    """
    if not isinstance(record, dict):
        raise ValueError("record must be an object")
    fem = record.get("fem", {})
    if fem is None:
        fem = {}
    if not isinstance(fem, dict):
        raise ValueError("record.fem must be an object")
    request = deepcopy(fem)
    _put_if_absent(request, "schema_version", FEM_REQUEST_SCHEMA_VERSION)
    _put_if_absent(request, "record_id", record.get("record_id"))
    for key, value in CANONICAL_UNITS.items():
        _put_if_absent(request, "units." + key, value)

    device = record.get("device") or {}
    geometry = device.get("geometry") or {}
    measurement = record.get("measurement") or {}
    record_bias = measurement.get("bias") or {}
    options = record.get("options") or {}
    analysis_options = record.get("analysis_options") or {}
    for name, value in (("device", device), ("device.geometry", geometry),
                        ("measurement", measurement), ("measurement.bias", record_bias),
                        ("options", options), ("analysis_options", analysis_options)):
        if not isinstance(value, dict):
            raise ValueError(name + " must be an object")

    _put_if_absent(request, "channel.length_cm",
                   _first(geometry.get("channel_length_cm"), device.get("L_cm")))
    _put_if_absent(request, "channel.width_cm",
                   _first(geometry.get("channel_width_cm"), device.get("W_cm")))
    _put_if_absent(request, "channel.thickness_cm",
                   _first(geometry.get("channel_thickness_cm"),
                          device.get("channel_thickness_cm"), device.get("thickness_cm")))
    _put_if_absent(request, "probes.separation_cm",
                   _first(device.get("probe_distance_cm"), device.get("d4p_cm")))
    _put_if_absent(request, "gate.capacitance_F_cm2",
                   _first(device.get("gate_capacitance_F_cm2"), device.get("Ci_F_cm2")))
    _put_if_absent(request, "gate.threshold_V",
                   _first(analysis_options.get("threshold_V"), options.get("vth_V"),
                          analysis_options.get("vth_V"), options.get("threshold_V")))
    _put_if_absent(request, "bias.source_V",
                   _first(record_bias.get("source_V"), measurement.get("source_V")))
    _put_if_absent(request, "bias.drain_V",
                   _first(record_bias.get("drain_V"), measurement.get("vds_V")))
    _put_if_absent(request, "bias.gate_V",
                   _first(record_bias.get("gate_V"), measurement.get("vg_V")))
    _put_if_absent(request, "conductivity_anisotropy",
                   device.get("conductivity_anisotropy"))
    _put_if_absent(request, "contacts", device.get("contacts"))

    missing = [path for path in _REQUIRED_LEAVES
               if _at(request, path) is _MISSING or _at(request, path) is None]
    errors = _validation_errors(request)
    return {
        "request": request,
        "ready": not missing and not errors,
        "missing_fields": missing,
        "validation_errors": errors,
    }


__all__ = ["CANONICAL_UNITS", "FEM_REQUEST_SCHEMA_VERSION",
           "build_fem_request", "validate_fem_request"]
