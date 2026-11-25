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
tin-perovskite devices: the short-channel 2P device gave a linear effective
mobility near 2 cm² V⁻¹ s⁻¹ and a saturation derivative peak near 5.5.
The Hall bar on the same chip gave a low-field four-probe value of
3.4 ± 0.2 cm² V⁻¹ s⁻¹. `fetcheck` takes
a literature FET record and returns the reported value, a dimensioned
reliability verdict, and — where the evidence allows — a corrected mobility
with full provenance.

## Quickstart

From the root of a fresh checkout, with Python 3.9 or newer:

```shell
python -m pip install .
fetcheck assess examples/record_4pp.json -o result_4pp.json
```

The bundled synthetic example yields a `PASS` verdict and a Hofstein mobility
of approximately 3.4 cm²/(V·s). Open `result_4pp.json` for the valid gate
window, checks and assumptions behind that value.

| Task | Command |
|---|---|
| Run the built-in self-check | `fetcheck check` |
| Assess a two-probe example | `fetcheck assess examples/record_2p.json -o result_2p.json` |
| Assess a batch | `fetcheck batch examples/demo_batch.csv -o results.csv` |

## Mobility extraction workflow

![Six-panel workflow from a synthetic transfer curve to two- and four-probe mobility](docs/figures/mobility_extraction_workflow.png)

**Figure 1 | Two- and four-probe mobility from one synthetic gate sweep.**
**a,b**, The same terminal current is shown on semilog and linear axes.
The dashed tangent marks the local slope at V_G = +40 V.
**c,d**, Eq. 1 converts the slope to apparent two-probe mobility at the
marked gate voltage and across the sweep. Gate-dependent contact resistance
and mobility affect the derivative.
**e,f**, The same drain current and both internal probe voltages enter
the Hofstein extraction (Eq. 8). Markers show every third valid sample
and the highlighted value at +40 V.

The synthetic device uses the Hall-bar geometry and voltage scale of
Zhang et al. Fig. 2 and Fig. S2, with V_DS = −3 V and V_th = +94 V.
The terminal current is about 3 µA at V_G = −40 V. Shading marks the
near-turn-on range above +80 V, where the 4PP result is omitted.
[SVG](docs/figures/mobility_extraction_workflow.svg) ·
[PDF](docs/figures/mobility_extraction_workflow.pdf).

![Synthetic mobility demonstration](docs/figures/fig_mobility_distortion.png)

*Supplementary synthetic comparison of short-channel 2P and Hall-bar 4PP
geometries. The model specifies μ(V_G) and R_C(V_G) directly.
(a) Contact resistance distorts the 2P derivative extraction
in two directions — underestimation by the contact voltage drop, and a
spurious near-threshold hump from ∂R_C/∂V_G; (b) the gated 4PP Hofstein
inversion recovers the truth, and the reliability factor ranks 4PP
(r = 0.97) above 2P (r = 0.88). The figure illustrates a synthetic GCA
device, not a validation on measured data; machine-precision recovery within
that generator is an implementation consistency test and does not establish
general accuracy for real devices. The measured-data benchmark is
[here](benchmarks/zhang2025/README.md).*

![2P vs 4PP device schematic](docs/figures/fig_device_schematic.svg)

*The two current terminals span the contact and channel voltage drops.
The two internal voltage probes measure the drop across a segment of the channel.*

## Regenerate the figures

Run these commands from the repository root. The generators write PNG, SVG
and PDF to `docs/figures/`. They run headlessly and use bundled synthetic inputs.

```shell
python -m pip install ".[plot]"
python examples/make_mobility_workflow.py
python examples/make_readme_fig.py
python examples/make_readme_schematic.py
```

## Python API

```python
import json
from pathlib import Path

from fetcheck import assess_record

record = json.loads(Path("examples/record_4pp.json").read_text(encoding="utf-8"))
report = assess_record(record)
print(report["verdict"])
```

The CLI also accepts a directory of JSON records. It reports malformed
records and continues processing the directory. Exit status 1 indicates
invalid records. Exit status 2 indicates an invocation or input-location error.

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
