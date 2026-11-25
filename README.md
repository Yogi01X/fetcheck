# fetcheck — reliability checks for literature-reported FET mobility

[![tests](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml)
[![python ≥3.9](https://img.shields.io/badge/python-%E2%89%A53.9-blue.svg)](https://www.python.org/downloads/)
[![version 0.2.1](https://img.shields.io/badge/version-0.2.1-informational.svg)]()
[![license MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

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
perovskite and organic FETs almost every published value comes from two-probe
transfer curves and textbook derivative formulas — formulas that fail in
*opposite* directions when contact resistance is significant or the mobility
depends on gate voltage. Zhang et al. (2025) mapped both failure modes on
tin-perovskite devices: the short-channel 2P device gave a linear effective
mobility near 2 cm² V⁻¹ s⁻¹ and a saturation derivative peak near 5.5, while
the Hall bar on the same chip gave a low-field four-probe value of
3.4 ± 0.2 cm² V⁻¹ s⁻¹. `fetcheck` takes a literature FET record and returns
the reported value, a dimensioned reliability verdict, and — where the
evidence allows — a corrected mobility with full provenance.

## Contents

- [What fetcheck checks](#what-fetcheck-checks)
- [Device geometry and measurement](#device-geometry-and-measurement)
- [Why contact resistance matters](#why-contact-resistance-matters)
- [Quickstart](#quickstart)
- [Python API](#python-api)
- [Scientific scope](#scientific-scope)
- [Database contract and extensibility](#database-contract-and-extensibility)
- [Validation and benchmark](#validation-and-benchmark)
- [Regenerate the figures](#regenerate-the-figures)
- [Migration from 0.1](#migration-from-01)
- [License and citation](#license-and-citation)

## What fetcheck checks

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

## Device geometry and measurement

![Animated gated two-probe and four-probe measurement](docs/figures/fig_device_schematic.gif)

**Figure 2 | Gated two-probe and four-probe measurement.** The animation
assembles the device and its measurement: the stack forms, the bias V_SD is
applied across S–D with the source at the reference potential and the gate
biased by V_GS (both panels are gated measurements), carriers flow along the
accumulation layer, the 4PP probes join, and the equivalent circuit fills in.
**a**, Two-probe (2P): the terminal reading V_DS spans the channel drop plus
both contact drops, V_DS = V_ch + I_DS (R_C,S + R_C,D).
**b**, Gated four-probe (4PP): the same bias arrangement, with two narrow
voltage probes V_P1 and V_P2 between S and D. A high-impedance voltmeter
reads V_12 = V_P1 − V_P2 across a channel segment, excluding the contact
regions; the probes draw no current.
**c**, Equivalent series circuit: R_C,S and R_C,D sit at the
contact–channel interfaces where carriers are injected into the
accumulation layer, in series with the channel resistance R_ch.
Static [SVG](docs/figures/fig_device_schematic.svg) ·
[PNG](docs/figures/fig_device_schematic.png) ·
[PDF](docs/figures/fig_device_schematic.pdf).

## Why contact resistance matters

![Animated sweep of contact resistance: 2P distortion vs gated 4PP recovery](docs/figures/anim_rc_sweep.gif)

*The animation sweeps contact resistance on a synthetic Hall-bar device
(V_DS = −3 V, L/W = 600/120 µm, µ(V_G) and R_C(V_G) from the Zhang et al.
model): the 2P slope-extracted mobility moves with R_C and picks up a
spurious near-threshold hump from ∂R_C/∂V_G, while the gated four-probe
Hofstein inversion recovers the specified µ(V_G) exactly. A static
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

![Measured-data animation: one Zhang et al. sweep, 2P vs 4PP extraction](docs/figures/zhang_measured_transfer.gif)

*One measured sweep from the four-probe device (Zhang et al. dataset, 295 K,
V_DS = −3 V, 100 → −40 V; Cambridge Apollo, CC BY 4.0). At V_G = −30 V the
dashed tangent gives the 2P apparent mobility, and the green curve gives the
4PP Hofstein extraction from the same current plus the two internal probe
voltages.*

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

## Regenerate the figures

Run these commands from the repository root. The generators write PNG, SVG
and PDF to `docs/figures/`. They run headlessly and use bundled synthetic
inputs (plus the benchmark dataset for the measured-data figure).

```shell
python -m pip install ".[plot]"
python examples/make_mobility_workflow.py
python examples/make_readme_schematic.py
python examples/make_readme_anim.py
python examples/make_zhang_measured_demo.py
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
