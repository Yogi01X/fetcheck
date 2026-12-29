---
name: fetcheck
description: Evidence-gated OFET field-effect mobility auditing (2P linear, saturation, and gated 4PP Hofstein) with gate-leakage, polarity, and applicability checks.
---

# fetcheck Agent Guide

Use `fetcheck` to audit organic field-effect transistor (OFET) mobility claims without overwriting source files or masking invalid measurements.

## Verified CLI Commands

Always pass `-o` pointing to an output directory or file outside the input directory (e.g., `./output/`):

```bash
fetcheck check
fetcheck assess path/to/record.json -o ./output/report.json
fetcheck assess path/to/records_dir/ -o ./output/reports/
fetcheck batch path/to/devices.csv -o ./output/batch_out.csv
```

When `-o` is omitted, outputs are written to the current working directory (`./reports/` for `assess`, `./<stem>_out.csv` for `batch`). To keep the input directory read-only, always prefer an explicit external `-o` path; if you omit `-o`, verify that the resolved default destination (`./reports/` or `./<stem>_out.csv`) does not point to or inside the input directory (for example, running `fetcheck assess ./reports/` from its parent still writes into `./reports/`).

## Read-Only Input Rule

- Never write reports, temporary scripts, or modified data into `./input/` or the source dataset folder.
- Preserve original author-reported values separately from extracted estimates and recommended (`corrected`) values.

## Applicability & Verdict Rules

- **`reported` vs `estimates[]` vs `corrected`**: Never promote an unverified or failing estimate to `corrected`.
- **Two-probe linear**: Requires `vth_V`, `carrier_type`, explicit `fit_range_lin`, and deep-linear condition `|VDS| / |VG - VTH| < 0.05`.
- **Two-probe saturation**: In batch CSV, set `regime=saturation` and `saturation_valid=true` only after output-characteristic confirmation; otherwise the record remains unrecommended.
- **Gated 4PP (`fet_4pp`)**: Requires `d4p_cm` and both `vp1_V` / `vp2_V` curve columns. Conflicting aliases (e.g., `analysis_options.fit_range_V` vs `options.fit_range_4pp`) are rejected as `INVALID DATA`.
- **Gate leakage (`ig_A`)**:
  - `|IG| / |IDS| > 1%` (`max_gate_to_drain_ratio`, default `0.01`): `CAUTION` / `WARN`, blocks recommendation (`recommended_estimate_id = null`).
  - `|IG| / |IDS| > 10%` (`severe_gate_to_drain_ratio`, default `0.10`): `UNRELIABLE` / `FAIL` (gradual channel approximation invalidated), blocks recommendation.
- **OECT / non-FET**: Do not apply OFET equations to electrochemical bulk-doping devices; report `NOT APPLICABLE`.

## Canonical Units & Conversion Checklist

Verify units before quoting numbers in a report:

- **Channel length / width / probe spacing**: `cm` (`1 cm = 10,000 μm`; e.g., `L = 0.0005 cm = 5 μm`, `0.005 cm = 50 μm`).
- **Gate capacitance `Ci`**: `F/cm²` (`1 nF/cm² = 10⁻⁹ F/cm²`).
- **Voltages**: `V` (`vg_V`, `vds_V`, `vth_V`, `vp1_V`, `vp2_V`).
- **Currents**: `A` (`ids_A`, `ig_A`).
- **Mobility**: `cm²/(V·s)`.

## Batch & Reporting Integrity

- Cross-check `batch_out.csv` rows against single-record `assess` results when auditing mixed suites.
- Disclose any `INSUFFICIENT DATA`, `INVALID DATA`, or `UNRELIABLE` rows explicitly; never drop or silently coerce failing rows.
