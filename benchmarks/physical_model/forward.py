"""Independent forward gradual-channel approximation (GCA) for synthetic tests.

This module deliberately has no FETCheck imports.  It implements channel and
contact physics only; instrument noise and quantisation live in ``generate.py``.
No inverse mobility extraction or fitting routine is used to establish truth.

Sign convention: holes, source at 0 V, VDS < 0 and IDS < 0.  Internally U =
VTH - VG > 0, V = -V_channel > 0, and J = -IDS > 0.  The gate-dependent
intrinsic mobility mu(U) = mu0 * (1 + alpha*U/U_REF) is uniform along the
channel for one transfer point.  The exact channel moment is

    F(U,V) = mu(U) * integral_(U-V)^U q dq
           = mu(U) * (U^2-(U-V)^2)/2.

With A(x) = integral_0^x ds/mu_profile(s), the current and probe drops obey

    J = W*Ci*F(U,Vch)/A(L),
    F(U,Vp) = J*A(x)/(W*Ci),
    VDS_magnitude = Vch + J*RC(U).

For a uniform channel A(x)=x (because mu is already in F).  Bisection solves
only these forward algebraic equations.  Expected constant-case mobilities are
mu0 directly, not outputs of an inverse extractor.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

U_REF_V = 50.0


@dataclass(frozen=True)
class Geometry:
    length_cm: float = 0.10
    width_cm: float = 0.10
    capacitance_F_cm2: float = 1.0e-8
    probe_distance_cm: float = 0.06


def charge_moment(U, V, mu0=2.0, alpha=0.0, u_ref=U_REF_V):
    """Exact GCA moment mu(U)*integral(q dq) from q=U-V to U."""
    U, V = np.asarray(U, dtype=float), np.asarray(V, dtype=float)
    if np.any(U <= 0) or np.any(V < 0) or np.any(V > U):
        raise ValueError("charge_moment requires U > 0 and 0 <= V <= U")
    if mu0 <= 0 or u_ref <= 0:
        raise ValueError("mu0 and u_ref must be positive")
    lower = U - V
    mobility = mu0 * (1.0 + alpha * U / u_ref)
    return mobility * 0.5 * (U * U - lower * lower)


def resistance_integral(x_cm, profile: Optional[Sequence[Tuple[float, float]]],
                        geometry=Geometry()):
    """A(x)=integral ds/mu(s), with piecewise-constant (x_end, mu) segments."""
    if profile is None:
        return float(x_cm)
    x = float(x_cm)
    if x < -1e-14 or x > geometry.length_cm + 1e-12:
        raise ValueError("probe position lies outside the channel")
    x = min(max(x, 0.0), geometry.length_cm)
    if not profile or abs(float(profile[-1][0]) - geometry.length_cm) > 1e-10:
        raise ValueError("profile must end at the channel length")
    start = 0.0
    result = 0.0
    for end, mobility in profile:
        end, mobility = float(end), float(mobility)
        if end <= start or mobility <= 0:
            raise ValueError("profile segments need increasing ends and positive mobility")
        used_end = min(x, end)
        if used_end > start:
            result += (used_end - start) / mobility
        start = end
        if start >= x:
            break
    if x > start + 1e-12:
        raise ValueError("profile does not cover the requested position")
    return result


def contact_resistance(U, rc_ohm=0.0, rc_gate_ohm=0.0, rc_gate_scale_V=40.0):
    """Total source+drain RC(U)=rc_ohm+rc_gate_ohm*exp(-U/scale)."""
    U = np.asarray(U, dtype=float)
    if rc_ohm < 0 or rc_gate_ohm < 0 or rc_gate_scale_V <= 0:
        raise ValueError("contact parameters must be nonnegative and scale positive")
    return rc_ohm + rc_gate_ohm * np.exp(-U / rc_gate_scale_V)


def _bisect_root(function, lower, upper):
    """Deterministic forward-only bisection with a fixed iteration budget."""
    flo, fhi = float(function(lower)), float(function(upper))
    if flo == 0:
        return float(lower)
    if fhi == 0:
        return float(upper)
    if not np.isfinite(flo + fhi) or flo * fhi > 0:
        raise ValueError("forward root is not bracketed")
    for _ in range(100):
        middle = 0.5 * (lower + upper)
        fm = float(function(middle))
        if fm == 0 or upper - lower < 2e-14:
            return float(middle)
        if flo * fm <= 0:
            upper, fhi = middle, fm
        else:
            lower, flo = middle, fm
    return 0.5 * (lower + upper)


def solve_channel_drop(U, vds_magnitude, geometry=Geometry(), *, mu0=2.0,
                       alpha=0.0, rc_ohm=0.0, rc_gate_ohm=0.0,
                       rc_gate_scale_V=40.0, profile=None):
    """Solve applied drain bias = channel drop + ohmic contact drop."""
    U, vds_magnitude = float(U), float(vds_magnitude)
    if U <= vds_magnitude or vds_magnitude <= 0:
        raise ValueError("deep-linear forward model requires U > |VDS| > 0")
    a_full = resistance_integral(geometry.length_cm, profile, geometry)
    rc = float(contact_resistance(U, rc_ohm, rc_gate_ohm, rc_gate_scale_V))

    def current(vch):
        moment = (charge_moment(U, vch, 1.0, 0.0) if profile is not None else
                  charge_moment(U, vch, mu0, alpha))
        return geometry.width_cm * geometry.capacitance_F_cm2 * moment / a_full

    def residual(vch):
        return vch + current(vch) * rc - vds_magnitude

    vch = _bisect_root(residual, 0.0, vds_magnitude)
    return vch, float(current(vch)), rc


def probe_drop(U, current, position_cm, geometry=Geometry(), *, mu0=2.0,
               alpha=0.0, profile=None):
    """Numerically invert the forward probe-drop moment, never mobility data."""
    a_x = resistance_integral(position_cm, profile, geometry)
    target = current * a_x / (geometry.width_cm * geometry.capacitance_F_cm2)
    maximum = float(charge_moment(U, U, 1.0, 0.0) if profile is not None else
                    charge_moment(U, U, mu0, alpha))
    if target < 0 or target > maximum * (1 + 1e-11):
        raise ValueError("probe drop is outside the available channel moment")

    def residual(voltage):
        moment = (charge_moment(U, voltage, 1.0, 0.0) if profile is not None else
                  charge_moment(U, voltage, mu0, alpha))
        return float(moment) - target

    return _bisect_root(residual, 0.0, U)


def constant_probe_drop_analytic(U, current, position_cm, geometry=Geometry(),
                                 mu0=2.0):
    """Independent closed-form probe anchor for constant mobility, RC-free."""
    target = current * position_cm / (
        geometry.width_cm * geometry.capacitance_F_cm2 * mu0)
    radicand = U * U - 2.0 * target
    if radicand < -1e-12:
        raise ValueError("no constant-mobility probe solution")
    return U - np.sqrt(max(0.0, radicand))


def forward_point(U, vds_magnitude, geometry=Geometry(), *, nominal_d4p_cm=None,
                  probe_positions_cm=None, **parameters):
    """Return one physical point before instrument effects.

    ``probe_positions_cm=(drain_side_x, source_side_x)`` allows actual probe
    positions to differ from the nominal metadata spacing.  The returned truth
    is local mu(U) for uniform channels and the actual probe-region harmonic
    mobility for a nonuniform profile.  The latter is a numerical reference,
    not an assertion that the uniform-channel inverse model is admissible.
    """
    profile = parameters.get("profile")
    mu0 = parameters.get("mu0", 2.0)
    alpha = parameters.get("alpha", 0.0)
    vch, current, rc = solve_channel_drop(
        U, vds_magnitude, geometry, **parameters)
    d = geometry.probe_distance_cm if nominal_d4p_cm is None else nominal_d4p_cm
    if probe_positions_cm is None:
        x1 = 0.5 * (geometry.length_cm + d)
        x2 = 0.5 * (geometry.length_cm - d)
    else:
        x1, x2 = map(float, probe_positions_cm)
        if not geometry.length_cm > x1 > x2 > 0:
            raise ValueError("require L > drain-side probe > source-side probe > 0")
    vp1 = probe_drop(U, current, x1, geometry, mu0=mu0,
                     alpha=alpha, profile=profile)
    vp2 = probe_drop(U, current, x2, geometry, mu0=mu0,
                     alpha=alpha, profile=profile)
    if profile is None:
        truth = mu0 * (1.0 + alpha * U / U_REF_V)
        whole_truth = truth
    else:
        a_probe = (resistance_integral(x1, profile, geometry)
                   - resistance_integral(x2, profile, geometry))
        truth = (x1 - x2) / a_probe
        whole_truth = geometry.length_cm / resistance_integral(
            geometry.length_cm, profile, geometry)
    return {
        "U_V": float(U), "channel_drop_V": float(vch),
        "current_magnitude_A": float(current), "contact_resistance_ohm": rc,
        "ids_A": -float(current), "vp1_V": -float(vp1), "vp2_V": -float(vp2),
        "probe_positions_cm": [float(x1), float(x2)],
        "truth_mobility_cm2_Vs": float(truth),
        "whole_channel_harmonic_mobility_cm2_Vs": float(whole_truth),
    }


def forward_transfer(vg_V, vth_V, vds_V, geometry=Geometry(), **parameters):
    """Vector wrapper returning pristine channel/contact-layer arrays."""
    vg = np.asarray(vg_V, dtype=float)
    points = [forward_point(float(vth_V - gate), abs(float(vds_V)), geometry,
                            **parameters) for gate in vg]
    return {
        "vg_V": vg.tolist(),
        "ids_A": [p["ids_A"] for p in points],
        "vp1_V": [p["vp1_V"] for p in points],
        "vp2_V": [p["vp2_V"] for p in points],
        "vds_V": float(vds_V),
        "truth_mobility_cm2_Vs": [p["truth_mobility_cm2_Vs"] for p in points],
        "whole_channel_harmonic_mobility_cm2_Vs": [
            p["whole_channel_harmonic_mobility_cm2_Vs"] for p in points],
        "physical_points": points,
    }
