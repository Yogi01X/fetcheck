# fetcheck — reliability checks for literature-reported FET mobility

[![tests](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml)
[![python ≥3.9](https://img.shields.io/badge/python-%E2%89%A53.9-blue.svg)](https://www.python.org/downloads/)
[![version 0.2.1](https://img.shields.io/badge/version-0.2.1-informational.svg)]()
[![license MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

![How fetcheck turns a literature FET record into an auditable mobility report](docs/figures/overview_flow.gif)

*How it works: read the record, check the physical evidence, re-extract mobility,
and return a verdict with an eligible correction and provenance.*
[Static SVG](docs/figures/overview_flow.svg) ·
[PDF](docs/figures/overview_flow.pdf).

**Two-probe apparent, reliability-adjusted effective, and gated four-probe
mobility — re-extracted from a literature FET record, checked against the
gradual-channel and bias conditions, and returned with a dimensioned verdict
and, where the evidence allows, a corrected value with full provenance.**

`fetcheck` is an **OECheck** package (version 0.2.1, release candidate). Its
physical framework comes from [Zhang et al. 2025](https://doi.org/10.1002/aelm.202400924)
(gated four-probe Hofstein extraction and contact-resistance characterisation)
and [Choi et al. 2018](https://doi.org/10.1038/nmat5035) (the reliability
factor).

A reported mobility is only as good as the formula used to extract it. In
perovskite and organic FETs, many published values come from two-probe
transfer curves and textbook derivative formulas — formulas that can fail in
*opposite* directions when contact resistance is significant or the mobility
depends on gate voltage. Zhang et al. (2025) mapped both failure modes on
tin-perovskite devices: the short-channel 2P device gave a linear effective
mobility near 2 cm² V⁻¹ s⁻¹ and a saturation derivative peak near 5.5, while
the Hall bar on the same chip gave a low-field four-probe value of
3.4 ± 0.2 cm² V⁻¹ s⁻¹. `fetcheck` takes a literature FET record and returns
the reported value, a dimensioned reliability verdict, and — where the
evidence allows — a corrected mobility with full provenance.

**Designed for:** organic-electronics database curators, FET researchers,
literature reviewers, and agent workflows that need deterministic audit tools.
It is not an instrument-control or device-performance-prediction package.
[Business value, solution, measured evidence, agent comparison, and attribution](docs/VALUE_AND_EVALUATION.md).

## Contents

- [What fetcheck checks](#what-fetcheck-checks)
- [Device geometry and measurement](#device-geometry-and-measurement)
- [Why contact resistance matters](#why-contact-resistance-matters)
- [Quickstart](#quickstart)
- [Python API](#python-api)
- [Scientific scope](#scientific-scope)
- [Database contract and extensibility](#database-contract-and-extensibility)
- [Validation and benchmark](#validation-and-benchmark)
- [Value, evidence, and attribution](docs/VALUE_AND_EVALUATION.md)
- [Regenerate the figures](#regenerate-the-figures)
- [Migration from 0.1](#migration-from-01)
- [License and citation](#license-and-citation)

## What fetcheck checks

![Three-step workflow from a synthetic transfer curve to two- and four-probe mobility](docs/figures/mobility_extraction_workflow.png)

**Figure 1 | Two- and four-probe mobility from one synthetic gate sweep.**
**a**, Measure the transfer curve and take its local slope at V_G = +40 V.
**b**, Eq. 1 converts that slope to the apparent two-probe mobility.
**c**, Adding V_P1 and V_P2 and applying the Hofstein extraction (Eq. 8)
gives the four-probe mobility from the same drain current.
The synthetic device uses the Hall-bar geometry and voltage scale of
Zhang et al. Fig. 2 and Fig. S2, with V_DS = −3 V and V_th = +94 V.
Shading marks the near-turn-on range above +80 V, where the 4PP result is omitted.
[SVG](docs/figures/mobility_extraction_workflow.svg) ·
[PDF](docs/figures/mobility_extraction_workflow.pdf).

## Device geometry and measurement

![Gated two-probe and four-probe measurement](docs/figures/fig_device_schematic.png)

**Figure 2 | Gated two-probe and four-probe measurement.**
**a**, Two-probe (2P): the bias V_SD is applied across S–D with the source
at the reference potential and the gate biased by V_GS. The terminal reading
spans the channel drop plus both contact drops:
V_DS = V_ch + I_DS (R_C,S + R_C,D).
**b**, Gated four-probe (4PP): the same S–D bias is used, while two narrow
voltage probes V_P1 and V_P2 measure V_12 = V_P1 − V_P2 across a channel
segment with a high-impedance voltmeter. The probes draw no current, so the
contact drops are excluded. R_C,S and R_C,D are drawn at the
contact–channel interfaces where carriers are injected.
[SVG](docs/figures/fig_device_schematic.svg) ·
[PDF](docs/figures/fig_device_schematic.pdf).

## Why contact resistance matters

![Animated sweep of contact resistance: 2P distortion vs gated 4PP recovery](docs/figures/anim_rc_sweep.gif)

*Four steps with fixed axes: read the transfer curve, convert its slope to
2P mobility, increase contact resistance to see the 2P result move, then add
V_P1 and V_P2 to recover the model input with gated 4PP Hofstein extraction
(Eq. 8). The synthetic Hall bar uses V_DS = −3 V, L/W = 600/120 µm, and
µ(V_G) and R_C(V_G) from the Zhang et al. model. A static
[poster](docs/figures/anim_rc_sweep_poster.png) of the final frame is
also available. The figure illustrates a synthetic GCA device, not a
validation on measured data; machine-precision recovery within that
generator is an implementation consistency test and does not establish
general accuracy for real devices. The measured-data benchmark is
[here](benchmarks/zhang2025/README.md).*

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

## Validation and benchmark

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
An external trial on published FET mobility records (Bittle 2016, Zhu 2022,
IIT-Flexterra 2021, Steffens 2025 — 14 records, 6 sources) is documented in
[docs/LITERATURE_TRIAL.md](docs/LITERATURE_TRIAL.md) with a review
[dashboard](docs/literature_trial/dashboard.html).

### Agent-comparison pilot

A single-run, six-record FET/Hall audit compared identical inputs under three
conditions. A strict pass requires the correct verdict, corrected-field
value/eligibility, and decisive rationale.

| Condition | Strict records | Component score |
|---|---:|---:|
| Blank agent, no SKILL | 1/6 (16.7%) | 6/18 (33.3%) |
| Two-sentence domain prompt | 2/6 (33.3%) | 11/18 (61.1%) |
| Explicit OECheck SKILL calling the packages | 6/6 (100%) | 18/18 (100%) |

The observed absolute strict-accuracy gains are +83.3 percentage points over
the blank agent and +66.7 points over the simple prompt. These are pilot
observations, not a statistically powered model ranking; no runtime or token
saving is claimed. Inputs, raw outputs, scoring, and limitations are in
[docs/agent_evaluation](docs/agent_evaluation/README.md). No numerical uplift
is claimed against a GitHub “Top SKILL” because the targeted search found no
public SKILL performing the same end-to-end reliability audit; adjacent projects
and the innovation boundary are compared in
[VALUE_AND_EVALUATION.md](docs/VALUE_AND_EVALUATION.md).

## Regenerate the figures

Run these commands from the repository root. The generators write PNG, SVG
and PDF to `docs/figures/`. They run headlessly and use bundled synthetic
inputs.

```shell
python -m pip install ".[plot]"
python examples/make_mobility_workflow.py
python examples/make_overview_flow.py
python examples/make_readme_schematic.py
python examples/make_readme_anim.py
```

## Migration from 0.1

Legacy input aliases remain accepted; conflicting old/new fields are rejected.
Supply explicit `gca_valid`, `carrier_type`, `threshold_V` and `fit_range_V`.
There is no fallback that copies an unverified reported value into corrected.
`corrected.quantity` is `effective_mobility` for reliability-adjusted results;
4PP estimates retain `mobility`. The corrected field aliases the selected
estimate in `estimates[]`. Verdicts add NOT APPLICABLE, INVALID DATA and ERROR.
Consumers should migrate by schema_version, not by guessing field availability.

## License and citation

License: MIT. Cite the software via [CITATION.cff](CITATION.cff) and cite the
model papers separately. Developed with support from the Bohr platform
(DeepPotential).
