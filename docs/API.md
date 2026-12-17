# FETCheck Python, JSON, CSV and FEM API

## Primary assessment API

```python
from fetcheck import assess_record

report = assess_record(record)  # input is not mutated
```

The canonical record/report schema remains `0.2.0`. Use canonical units: cm, V, A, F cm⁻² and cm² V⁻¹ s⁻¹. A 4PP record uses `measurement.technique="fet_4pp"` and one `curves.transfer_4pp` object containing strictly monotonic `vg_V`, aligned signed `ids_A`, `vp1_V`, `vp2_V`, and scalar `vds_V` (or the corresponding measurement drain bias). Geometry supplies channel length/width, gate capacitance and probe separation; analysis options supply `carrier_type`, `threshold_V`, and the applicable model evidence.

### Report decision contract

- `estimates[]` retains computational results. An estimate can have `eligible=false` and `quantity="diagnostic_mobility_quotient"`.
- `recommended_estimate_id` identifies the scientifically recommended eligible estimate, or is null.
- `corrected` is the legacy name for the selected recommendation. It is null when no eligible recommendation survives; it does not necessarily mean intrinsic or contact-corrected mobility.
- `database_eligibility` is an independent five-state admission decision. A recommendation does not imply `ACCEPTED`.
- `extracted.probe_quality.computationally_calculable` and `scientifically_recommendable` expose the first two 4PP states. The record-level `extracted.scientifically_recommendable_4pp` additionally includes fit-window and declared model-contradiction gates.

All seven public dimensions remain available at report top level and in CSV: input validity, measurement reliability, model applicability, extraction validity, reported-value consistency, uncertainty assessment and database eligibility.

## 4PP sign and reference conventions

The following options may be supplied in `analysis_options`; current/voltage conventions and source potential may alternatively be declared once in the curve or measurement object. Conflicting declarations are errors.

| Option | Values/default | Meaning |
|---|---|---|
| `carrier_type` | `hole` or `electron` | Physical convention: hole IDS/VDS and probe drops are negative; electron signs reverse. VP1 is drain-side and VP2 source-side. |
| `current_sign_convention` | `physics` (default), `instrument_reversed` | `instrument_reversed` multiplies the complete raw IDS branch by −1 before physical checks. It does not permit unexplained within-branch sign changes. |
| `voltage_sign_convention` | `physics` (default), `instrument_reversed` | Applies the analogous whole-branch transform to VDS, VP1 and VP2. |
| `source_potential_V` | Default 0 V | Explicit source reference; restored probe/drain potentials are shifted to this reference. |

Raw and convention-restored signed arrays are both returned. `mobility.hofstein_4pp(..., current_sign=±1)` is the audited signed numerical path. Its default legacy `current_sign=None` computes the absolute-current mathematical helper and does not establish polarity validity.

## Detection, SNR and uncertainty options

| Option | Default | Interpretation |
|---|---:|---|
| `current_detection_limit_A` | None | Values at/below this positive declared limit are censored/excluded. If all on-state values are censored, no reliable zero mobility or recommendation is produced. |
| `current_measurement_status` | `unknown` | `failed` blocks recommendation. `true_low_current` requires both detection-limit and current-noise evidence. `measured` declares a functioning channel but does not replace SNR/polarity checks. |
| `current_resolution_A`, `current_noise_A` | None | Full quantisation step and one-sigma noise; combined in quadrature. Current SNR must meet `min_current_snr` (default `min_snr=3`). |
| `probe_voltage_resolution_V`, `probe_voltage_noise_V` | None | Scalar, `[VP1, VP2]`, or `{vp1, vp2}` values; per-probe aliases are also accepted. Resolution contributes resolution/√12. |
| `threshold_uncertainty_V`, `probe_spacing_uncertainty_cm` | None | One-sigma inputs for first-order uncertainty propagation. |
| `probe_input_resistance_ohm` or `probe_loading_ratio` | None | Local loading screen only; it cannot prove non-invasiveness. |
| `probe_saturation` | None | Boolean aligned array in the curve. Explicit saturated points are excluded, not silently repaired. |

Missing precision remains incomplete/unknown, never zero uncertainty. Within-sweep intervals and perturbations are not device replicates or full systematic/model uncertainty.

## Trend, validity-population and stability options

| Option | Default | Gate |
|---|---:|---|
| `min_valid_points` | 3 | Minimum valid count; configurable implementation policy. |
| `min_valid_fraction` | 0.5 | Valid count divided by the accumulation/overdrive-eligible population, not by intentionally excluded subthreshold points. |
| `max_4pp_negative_gm_fraction` | 0.10 | Engineering gate on adjacent signed-current/overdrive pairs in original acquisition order. |
| `max_mobility_relative_iqr` | 0.20 | Warning threshold; gate dependence alone is not rejected. |
| `severe_mobility_relative_iqr` | 1.0 | Blocking robust-dispersion threshold. |
| `max_leave_one_out_median_change` | 0.10 | Warning threshold; more than 2.5 times this value blocks recommendation. Outliers remain visible and are not automatically deleted. |
| `n_perturbations`, `perturbation_seed` | 200, 20261216 | Seeded independent instrument-error perturbations of the median. |
| `max_perturbation_relative_std` | 0.20 | Blocking relative standard deviation of perturbed medians. |
| `max_perturbation_failure_fraction` | 0.05 | Blocking fraction of perturbation points with invalid sign/denominator/nonfinite result. |

Signed local conductance is $G_{4P}=I_{DS}/(V_{P1}-V_{P2})$ after convention restoration. Opposite-sign on-state current, within-branch reversals, nonpositive local conductance, reversed accumulation trend and unresolved zero/dropout behaviour block recommendation. A median or absolute value cannot override those failures.

## Declared model contradictions

A false value for any of the following 4PP options is a hard model gate:

- `uniform_conductivity_valid=false`: supplied structural/model evidence contradicts uniform-channel conductivity;
- `probe_shunting_valid=false`: available probe-geometry/FEM evidence contradicts the non-shunting point-probe approximation;
- `threshold_declaration_valid=false`: the declared threshold is known to be inconsistent with the reference device state.

These options do not infer the contradiction from curve smoothness. Absence of such evidence does not prove uniformity, non-shunting or threshold correctness. See [FOUR_PROBE_MODEL.md](FOUR_PROBE_MODEL.md).

## CLI and batch CSV

```bash
fetcheck assess record.json -o report.json
fetcheck assess records/ -o reports/
fetcheck batch records.csv -o decisions.csv
```

For source checkouts without an installed package, use `PYTHONPATH=src python -m fetcheck.cli ...` on POSIX or set `$env:PYTHONPATH="src"` in PowerShell.

Batch 4PP rows accept `technique=fet_4pp`, `d4p_cm`, sign/detection/noise options and a `curve_file` containing `vg_V,ids_A,vp1_V,vp2_V` and optional `probe_saturation`. `source_type`, `source_location`, `reported_method`, measurement conditions and `model_evidence` should be retained for equivalent API/CSV comparisons.

CSV distinguishes `mu_4pp_diagnostic`, `mu_4pp_recommended`, `recommended_estimate_id`, `corrected_mu`, `computationally_calculable`, `scientifically_recommendable` and `database_eligibility`. Blank recommendation/corrected fields are intentional nulls. The older `mu_4pp_hofstein` column is a diagnostic compatibility alias, not an admission indicator.

## Solver-independent FEM request API

```python
from fetcheck.fem_interface import build_fem_request, validate_fem_request

built = build_fem_request(record)
# built = {request, ready, missing_fields, validation_errors}
if built["ready"]:
    validate_fem_request(built["request"])  # returns None or raises ValueError
```

The strict schema is `src/fetcheck/schemas/fem_request.schema.json`. The request covers channel dimensions, source/drain rectangles, finite probe positions/sizes, probe separation, conductivity anisotropy, capacitance/threshold, scalar operating bias and optional contact properties. Readiness is not a FEM result, model validation or admission decision. No solver, mesh convergence test or shunting correction is implemented.

## Reproducible validation

```bash
python -m pytest -q
python evaluation/run_recheck_20261216_fetcheck.py
python benchmarks/physical_model/evaluate.py
python benchmarks/literature_cases/_work/build_benchmark.py
python examples/make_diagnostic_workbench.py
```

See [EXPERIMENTAL_BENCHMARK.md](EXPERIMENTAL_BENCHMARK.md), [SCIENTIFIC_VALIDATION_20261216.md](SCIENTIFIC_VALIDATION_20261216.md), and [WORKBENCH.md](WORKBENCH.md).
