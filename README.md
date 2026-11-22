# fetcheck — FET mobility checks

`fetcheck` version 0.2.1 (release candidate) is a standalone Python package
and an OECheck database plugin.

`fetcheck` implements 2P apparent mobility, a reliability-adjusted effective
mobility, gated 4PP Hofstein extraction, and contact-resistance helpers.
The physical framework comes from [Zhang et al. 2025](https://doi.org/10.1002/aelm.202400924)
and [Choi et al. 2018](https://doi.org/10.1038/nmat5035).

A reported mobility is only as good as the formula used to extract it. In
perovskite and organic FETs almost every published value comes from two-probe
transfer curves and textbook derivative formulas — formulas that fail in
*opposite* directions when contact resistance is significant or the mobility
depends on gate voltage. Zhang et al. (2025) mapped both failure modes on
tin-perovskite devices: 2P linear extraction gave ≈2 cm² V⁻¹ s⁻¹, 2P
saturation ≈5.5, against a four-point-probe value of 3.4 ± 0.2 cm² V⁻¹ s⁻¹
on the same device. `fetcheck` turns that critique into a checker: it takes
a literature FET record and returns the reported value, a dimensioned
reliability verdict, and — where the evidence allows — a corrected mobility
with full provenance.

![Synthetic mobility demonstration](docs/figures/fig_mobility_distortion.png)

*Synthetic demonstration device (true μ(V_G) and R_C(V_G) known by
construction). (a) Contact resistance distorts the 2P derivative extraction
in two directions — underestimation by the contact voltage drop, and a
spurious near-threshold hump from ∂R_C/∂V_G; (b) the gated 4PP Hofstein
inversion recovers the truth, and the reliability factor ranks 4PP
(r = 0.97) above 2P (r = 0.88). The figure illustrates a synthetic GCA
device, not a validation on measured data; machine-precision recovery within
that generator is an implementation consistency test and does not establish
general accuracy for real devices. The measured-data benchmark is
[here](benchmarks/zhang2025/README.md).*

| device geometry | contact-resistance sweep (animated) |
|---|---|
| ![2P vs 4PP device schematic](docs/figures/fig_device_schematic.svg) | ![apparent mobility degrading as contact resistance grows](docs/figures/anim_rc_sweep.gif) |

*Left: why two probes see the contact resistance and four probes do not.
Right: the same synthetic device as R_C·W is swept from 2 % to 200 % of its
paper-like value — the apparent mobility peels away from the truth
progressively. Regenerate with `examples/make_readme_schematic.py` and
`examples/make_readme_anim.py`.*

## Install and run

Python >=3.9, NumPy >=1.21. Matplotlib is optional.

```shell
python -m pip install .
fetcheck check
fetcheck assess examples/record_2p.json -o result_2p.json
fetcheck assess examples/record_4pp.json -o result_4pp.json
fetcheck batch examples/demo_batch.csv -o results.csv
```

These examples ship their inputs and run in a fresh checkout. All FET example
curves are explicitly synthetic. JSON directory input is supported; malformed
records produce an error report while other files continue. Exit status 1 means
one or more invalid inputs; 2 means an invocation/input-location error.

```python
from fetcheck import assess_record
report = assess_record(record)
```

## Scientific scope

Use FET records, not OECT records. Supply evidence for the gradual-channel
approximation via `analysis_options.gca_valid`, the carrier convention,
threshold and explicit fitting range. The caller is responsible for the
scientific justification; these fields are not automatic verification.

Linear fitting uses only accumulating points satisfying the configured
deep-linear ratio (default 0.05). No reference-device gate range is assumed.
For 4PP, supply probe geometry and potentials. The adapter checks local
accumulation, probe-potential bounds and finite extraction denominators.
Probe-saturation evidence and matched multi-bias series are optional additional
checks; absence is stated explicitly. Reference-study pinch-off fields are
never treated as a universal material constant.

`mu_eff = r * mu_fit` is effective mobility under the reliability convention,
not a universal contact correction or intrinsic mobility. FET 2P apparent
estimates are retained separately. Small L/W is a risk indicator, not proof that
a reported number is false. Threshold-hump window and field thresholds are
explicit configurable policies.

Geometry: cm; gate capacitance: F/cm^2; mobility: cm^2/(V s); R*W: ohm cm.
Split branches before assessment; retain signed raw measurements.

## Database contract and extensibility

See [SHARED_SCHEMA.md](SHARED_SCHEMA.md) and bundled
`fetcheck/schemas/record.schema.json` / `report.schema.json`.

The report distinguishes input validity, model applicability, information
completeness and criterion outcomes. It preserves the original reported value
and all method-specific estimates. A recommendation requires valid data and an
applicable model. Missing data do not certify the record. Invalid/non-finite
values never become a recommendation; strict JSON is enforced.

Computed estimates may still be retained for audit when input validity or model
applicability is incomplete, but they are marked `eligible: false` and cannot
populate `corrected`.

Checks use stable namespaced IDs and record their target: extraction-method
failure must not be interpreted as measurement failure. Report package version,
ruleset, configuration and input hash are retained.

The `oecheck.checks` entry point exposes `fetcheck.plugin:plugin`.
Install the optional OECheck host alongside independent check packages for
technique-based dispatch. New checks do not require editing fetcheck.

## Migration from 0.1

Legacy input aliases remain accepted; conflicting old/new fields are rejected.
Supply explicit `gca_valid`, `carrier_type`, `threshold_V` and `fit_range_V`.
There is no fallback that copies an unverified reported value into corrected.
`corrected.quantity` is `effective_mobility` for reliability-adjusted results;
4PP estimates retain `mobility`. The corrected field aliases the selected
estimate in `estimates[]`. Verdicts add NOT APPLICABLE, INVALID DATA and ERROR.
Consumers should migrate by schema_version, not by guessing field availability.

## Validation and contribution

```shell
python -m pip install ".[test]"
python -m pytest tests -q
```

Tests cover synthetic ground truth, finite inputs, applicability gates, both
input naming conventions, strict reports, batch isolation and installed schemas.
See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).
The [measured-data benchmark](benchmarks/zhang2025/README.md) processes 16 scan
branches from the public Zhang dataset, retains source hashes and transformations,
and checks a stated reference-condition subset against 3.4 +/- 0.2 cm2/Vs.
This is reference-study validation; cross-material independent validation remains
future work. A synthetic example is not counted as measured validation.
An external trial on two published FET mobility records (Bittle 2016,
Zhu 2022) is documented in [docs/LITERATURE_TRIAL.md](docs/LITERATURE_TRIAL.md).

License: MIT. Use CITATION.cff for software citation and cite the model papers
separately. Developed with support from the Bohr platform (DeepPotential).
