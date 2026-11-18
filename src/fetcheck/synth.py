"""Synthetic gradual-channel-approximation (GCA) device for self-checks.

NOT experimental data. A p-type accumulation FET with known, gate-voltage
dependent true mobility mu(VG) and contact resistance RC(VG), with
parameters mimicking the tin-perovskite devices of Zhang et al. 2025
(DOI: 10.1002/aelm.202400924). Used by `fetcheck check`, the unit tests
and the validation example as the single source of truth.

Model equations (magnitudes; signs re-applied by the callers):

    j = (W/L) Ci mu [ (ov - j Rs) u - u^2/2 ],   u = |VDS| - j (Rs + Rd)
    v(x) = (ov - j Rs) - sqrt((ov - j Rs)^2 - 2 j x / (W Ci mu))
    VP2 = -(j Rs + v(15 um)),  VP1 = -(j Rs + v(L - 15 um))
"""

from __future__ import annotations

import numpy as np

CI = 11.5e-9          # F/cm^2, 300 nm SiO2
VTH = 80.0            # V
L4, W4, D4P = 600e-4, 0.012, 570e-4   # 4PP Hall bar, L/W = 5
L2, W2 = 100e-4, 0.10                 # 2P device, L/W = 0.1
PROBE_EDGE = 15e-4                    # probes 15 um from each contact
SRC_FRAC = 0.8                        # source-side share of RC (paper: source >> drain)


def mu_true(ov):
    """True mobility: 2.4 -> 3.4 cm2/Vs with overdrive (trap-filling-like)."""
    return 3.4 * (1.0 - 0.3 * np.exp(-np.maximum(ov, 0.0) / 25.0))


def rc_w_true(ov):
    """RC x W [ohm cm]: large near threshold, ~320 on-state."""
    return 320.0 + 5.0e5 * np.exp(-np.maximum(ov, 0.0) / 12.0)


def sheet_conductance(ov):
    """G_square = Ci * mu * overdrive [S/sq]."""
    return CI * mu_true(ov) * ov


def gca_j(ov, vds_mag, L, W, rc_s, rc_d):
    """Channel-current magnitude j from the GCA with contact resistances.

    j = (W/L) Ci mu [(ov - j rc_s) u - u^2/2], u = |VDS| - j (rc_s+rc_d);
    j = 0 where ov <= |VDS|/2 (no accumulation channel in this demo).
    """
    a1 = (W / L) * CI * mu_true(ov)
    A = rc_s + rc_d
    q2 = a1 * (rc_s * A - 0.5 * A**2)
    q1 = -a1 * (A * (ov - vds_mag) + rc_s * vds_mag) - 1.0
    q0 = a1 * vds_mag * (ov - 0.5 * vds_mag)
    disc = q1**2 - 4 * q2 * q0
    with np.errstate(invalid="ignore", divide="ignore"):
        root = np.where(disc >= 0,
                        2.0 * q0 / (-q1 + np.sqrt(np.maximum(disc, 0))), np.nan)
    j = np.where(np.abs(q2) < 1e-30, q0 / np.maximum(-q1, 1e-30), root)
    return np.where(ov > 0.5 * vds_mag, np.abs(j), 0.0)


def chan_v(ov, j, x, L, W, rc_s):
    """Potential-drop magnitude from source-end channel start to x."""
    ove = ov - j * rc_s
    disc = ove**2 - 2.0 * j * x / (W * CI * mu_true(ov))
    with np.errstate(invalid="ignore"):
        v = np.where(disc >= 0, ove - np.sqrt(np.maximum(disc, 0)), np.nan)
    return np.where(j > 0, v, 0.0)


def transfer_4pp(vg, vds):
    """4PP transfer: returns (ids, vp1, vp2, ov) with signed p-type values."""
    ov = np.maximum(VTH - np.asarray(vg, dtype=float), 0.0)
    rc = rc_w_true(ov) / W4
    rc_s, rc_d = SRC_FRAC * rc, (1 - SRC_FRAC) * rc
    j = gca_j(ov, abs(vds), L4, W4, rc_s, rc_d)
    v15 = chan_v(ov, j, PROBE_EDGE, L4, W4, rc_s)
    v585 = chan_v(ov, j, L4 - PROBE_EDGE, L4, W4, rc_s)
    return -j, -(j * rc_s + v585), -(j * rc_s + v15), ov


def transfer_2p(vg, vds, L=L2, W=W2):
    """2P transfer: returns (ids, ov)."""
    ov = np.maximum(VTH - np.asarray(vg, dtype=float), 0.0)
    rc = rc_w_true(ov) / W
    j = gca_j(ov, abs(vds), L, W, SRC_FRAC * rc, (1 - SRC_FRAC) * rc)
    return -j, ov


def saturation_2p(vg, vds):
    """2P saturation-regime IDS: j = a2 (ov - j RC_s)^2."""
    ov = np.maximum(VTH - np.asarray(vg, dtype=float), 0.0)
    rc_s = SRC_FRAC * rc_w_true(ov) / W2
    a2 = (W2 / (2 * L2)) * CI * mu_true(ov)
    disc = (2 * a2 * rc_s * ov + 1) ** 2 - 4 * a2**2 * rc_s**2 * ov**2
    with np.errstate(invalid="ignore", divide="ignore"):
        denom = (2 * a2 * rc_s * ov + 1) + np.sqrt(np.maximum(disc, 0))
        j = np.where(denom > 0, 2 * a2 * ov**2 / np.maximum(denom, 1e-30), np.nan)
    return -np.abs(j), ov


def output_sweep_4pp(vg_fix, vds_array):
    """4PP output sweep at fixed VG: returns (ids, vp1, vp2)."""
    vds_array = np.asarray(vds_array, dtype=float)
    ov = np.full_like(vds_array, VTH - vg_fix)
    rc = rc_w_true(ov) / W4
    rc_s, rc_d = SRC_FRAC * rc, (1 - SRC_FRAC) * rc
    j = gca_j(ov, np.abs(vds_array), L4, W4, rc_s, rc_d)
    v15 = chan_v(ov, j, PROBE_EDGE, L4, W4, rc_s)
    v585 = chan_v(ov, j, L4 - PROBE_EDGE, L4, W4, rc_s)
    return -j, -(j * rc_s + v585), -(j * rc_s + v15)
