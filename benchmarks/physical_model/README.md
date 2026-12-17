# Independent physical-model benchmark

**Evidence classification: synthetic physical-model tests only.** These records
are generated from equations and fixed random seeds. They are not experimental
measurements, literature digitisation, or independent experimental validation.
The benchmark does not read or alter literature or Workbench files.

## Purpose and independence

The benchmark tests the public `fetcheck.assess_record` API against known
contact, channel, instrument-noise, and quantisation physics. Truth generation
is implemented in `forward.py` and `generate.py`, neither of which imports
FETCheck. In particular, they do **not** call `hofstein_4pp`, any other inverse
mobility extractor, or a fitting function. Only `evaluate.py` imports and calls
`assess_record` after records have been generated.

Files:

- `forward.py`: independent analytic GCA moments and deterministic forward
  bisection for channel/contact and probe equations;
- `generate.py`: case definitions, fixed seeds, separate instrument-noise and
  quantisation layers, and canonical FETCheck 0.2 record generation;
- `evaluate.py`: `assess_record` evaluation, per-replicate and aggregate
  metrics, one-at-a-time sensitivities, and deterministic JSON output;
- `records/`: generated synthetic records, including generative parameters and
  pristine truth for audit;
- `../../evaluation/physical_model_scores.json`: generated scores.

Run from the repository root:

```powershell
$env:PYTHONPATH = (Resolve-Path src).Path
python benchmarks\physical_model\evaluate.py
```

Optional `--cases name1,name2`, `--skip-sensitivity`, `--output`, and
`--records-dir` arguments support focused, reproducible runs. Output contains
no timestamp or random runtime state. Records and scores use sorted,
strict JSON (no NaN/Infinity).

## Forward model and assumptions

Geometry is `L=W=0.10 cm`, `D4P=0.06 cm`, and
`Ci=1e-8 F/cm^2`. Mobility is in `cm^2/(V s)`. The sweeps are p-type,
single-branch, deep-linear GCA curves with `VDS=-0.5 V`, overdrive
`U=VTH-VG=20,22,...,80 V`, temperature 295 K, no hysteresis, no leakage, and
no probe saturation by construction. All source and drain contact resistance
is lumped into total `RC(U)` on the drain side for this benchmark; the 4PP
probe potentials are referred to the source-side channel boundary.

For one transfer point, intrinsic mobility is uniform along a homogeneous
channel but may depend on gate overdrive:

```
mu(U) = mu0 * (1 + alpha*U/(50 V)).
```

For channel potential-drop magnitude `V`, define the exact analytic moment

```
F(U,V) = mu(U) * integral_(U-V)^U q dq
       = mu(U) * [U*V - V^2/2].
```

With `A(x)=integral_0^x ds/mu_profile(s)`, current magnitude `J=-IDS`, channel
drop `Vch`, and probe drop `Vp(x)` obey

```
J            = W*Ci*F(U,Vch)/A(L),
F(U,Vp(x))   = J*A(x)/(W*Ci),
|VDS|        = Vch + J*RC(U),
RC(U)        = rc_ohm + rc_gate_ohm*exp(-U/rc_gate_scale_V).
```

For a uniform channel, `mu` is already included in `F`, so `A(x)=x`. The two
forward algebraic equations are solved by a fixed 100-iteration bisection;
no inverse extraction formula is used. Nominal drain- and source-side probe
positions are `(L+D4P)/2` and `(L-D4P)/2`.

For a nonuniform channel, `F` uses unit mobility and the position-dependent
`A(x)` carries the conductivity profile. The benchmark profile is

```
mu(x)=0.8 for 0 <= x < 0.025 cm and 0.075 < x <= 0.10 cm;
mu(x)=3.2 for 0.025 <= x <= 0.075 cm.
```

The whole-channel harmonic mobility and actual probe-region harmonic mobility
are recorded separately. The latter is only a numerical reference for the 4PP
quotient; it does **not** make a uniform-channel inverse model scientifically
valid.

### Explicit layer separation

1. **Contact/channel layer:** `forward_transfer` produces pristine signed IDS,
   VP1, VP2 and analytic truth from the equations above.
2. **Instrument-noise layer:** `apply_instrument_noise` then adds independent
   zero-mean Gaussian IDS and/or VP1/VP2 errors. Probe-position realisations
   are independent per replicate and change the physical probe locations while
   metadata retains nominal `D4P` and the declared spacing uncertainty.
3. **Quantisation layer:** `apply_quantisation` finally rounds VP1/VP2 to the
   specified full voltage step. A seeded uniform phase in `[-step/2,step/2]`
   gives reproducible, non-identical rounding realisations. It is not treated
   as Gaussian noise. In uncertainty propagation, a full step `q` contributes
   the standard uniform-error convention `q/sqrt(12)`.

Noise, resolution, and quantisation metadata are supplied to the assessor.
Zero stochastic uncertainty on exact deterministic mathematical anchors is a
statement about the synthetic equations, not about a real instrument.

## Ground truth and scientific admissibility

For every uniform case, pointwise truth is the analytic `mu(U)`; constant-case
truth is exactly `mu0`. The summary reference is the median of those analytic
values on the assessor-valid gate grid. For nonuniform conductivity, the
reference is instead the exact actual probe-region harmonic mobility
`(x1-x2)/(A(x1)-A(x2))`, median over the same valid grid. References are never
obtained by fitting the generated current or by calling a mobility extractor.

Scientific admissibility is assigned from the known generative physics and
metadata **before** running FETCheck:

- homogeneous GCA cases with correctly declared threshold and precision are
  admissible, including the stated finite random/quantisation effects;
- nonuniform channel conductivity is a known uniform-model violation and is
  inadmissible even if every data-only check passes;
- sensitivity variants with `analysis_threshold_offset_V != 0` deliberately
  declare the wrong threshold and are inadmissible.

This ground-truth label is deliberately independent of curve smoothness,
goodness of fit, report verdict, and database admission.

## Cases and fixed seeds

| Case | Changed physics/input |
|---|---|
| `constant_mobility_no_contact` | `mu0=2`, `RC=0` |
| `constant_contact_resistance` | `rc_ohm=30 kohm` |
| `gate_dependent_contact_resistance` | `rc_gate_ohm=150 kohm`, scale 35 V |
| `gate_dependent_intrinsic_mobility` | `alpha=0.8` |
| `threshold_voltage_shift` | physical and declared `VTH=-7.5 V` |
| `gaussian_current_noise` | IDS sigma `3e-9 A` |
| `voltage_measurement_noise` | VP1/VP2 sigma `5e-5 V` each |
| `probe_position_uncertainty` | each actual probe offset sigma `2e-4 cm` |
| `finite_voltage_resolution` | VP1/VP2 full step `2e-4 V` |
| `mixed_contact_channel_effects` | `rc_ohm=20 kohm`, `rc_gate_ohm=100 kohm`, scale 35 V, `alpha=0.6` |
| `nonuniform_channel_conductivity` | piecewise profile above; known model violation |

Deterministic cases use one replicate with `seed=null`. Every noise, position,
and resolution case uses all five fixed seeds:

```
104729, 130363, 155921, 194471, 224737
```

Each random stream (current, voltage, position, quantisation) has a separate
stable seed offset derived without Python's salted `hash()`.

## Metrics

Every case and sensitivity variant reports replicate-level and aggregate
values, with explicit counts and nulls where unavailable.

- **Mobility bias:** recommended mobility minus the reference, in
  `cm^2/(V s)`. Aggregate `mobility_bias_cm2_Vs` is the replicate mean;
  median and RMSE are also included.
- **Relative error:** `abs(bias)/abs(reference)`. Mean, median, and maximum
  are reported. Signed relative error is retained per replicate.
- **False acceptance:** the known physics/input is scientifically
  inadmissible but FETCheck emits an eligible recommended mobility. This is a
  recommendation-level scientific error, not merely a verdict-string
  comparison. Thus an eligible value for nonuniform conductivity counts even
  if the tool cannot detect its cause.
- **False rejection:** an admissible replicate has no eligible recommended
  mobility.
- **Database false acceptance:** separately, an inadmissible replicate has
  `database_eligibility == "ACCEPTED"`. This stricter database metric does not
  hide recommendation-level false acceptance behind REVIEW_REQUIRED,
  CONDITIONAL, or INSUFFICIENT_EVIDENCE labels.
- **Uncertainty coverage:** where a valid 4PP point has positive propagated
  one-standard uncertainty, coverage is the fraction satisfying
  `abs(mu_point-mu_truth) <= 1.96*sigma` (plus only floating-root tolerance).
  Counts are pooled across seeds and valid points. Zero or missing sigma gives
  `NOT_AVAILABLE`, never zero coverage. This is nominal pointwise 95% coverage
  under first-order independent-error propagation, not an interval for the
  median and not evidence against unmodelled systematics.
- **Sensitivity:** one parameter changes at a time; all other settings and the
  same fixed seeds are held constant. Studies vary `mu0`, constant and
  gate-dependent RC, `alpha`, physical VTH, deliberately misdeclared VTH,
  current noise, voltage noise, probe-position sigma, voltage step, and
  nonuniform outer mobility.

Verdicts, failed/warning check IDs, and database eligibility distributions are
kept alongside numerical errors so that a small bias cannot be mistaken for
scientific acceptance.

## Test scope and limitations

`tests/test_physical_model_benchmark.py` checks closed-form forward anchors,
contact/channel consistency, nonuniform harmonic moments, independence from
inverse functions, valid record assessment, deterministic JSON, and metric
algebra/coverage consistency.

These tests cover only the specified synthetic GCA assumptions. They do not
establish saturation-regime accuracy, contact split recovery, hysteresis,
leakage, bias stress, trapping kinetics, frequency dependence, device-to-device
reproducibility, or experimental uncertainty. Multiple synthetic seeds quantify
only the implemented random layers. Small numerical error in a known-violating
case is not scientific validation, and PASS/database status cannot override the
ground-truth admissibility label.
