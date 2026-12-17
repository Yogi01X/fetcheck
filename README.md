# fetcheck

[![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org)
[![tests](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml/badge.svg)](https://github.com/Yogi01X/fetcheck/actions/workflows/tests.yml)
[![version](https://img.shields.io/badge/version-0.2.1-orange.svg)](CHANGELOG.md)
[![license MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

![FETCheck workflow](docs/figures/overview_flow.gif)

**Evidence-gated two-probe, effective and gated four-probe field-effect mobility for OFET literature records.** Built for experimentalists, database curators and reviewers who need reported values, corrections and provenance to remain distinct.

[Quick start](#quick-start) · [Scientific scope](#scientific-scope) · [Validation](#validation) · [Detailed value and evaluation](docs/VALUE_AND_EVALUATION.md)

## Four-probe reliability check

[Run the polarity controls](evaluation/run_recheck_20261216_fetcheck.py) · [Inspect the results](evaluation/recheck_20261216_fetcheck_after.json) · [Physical model](docs/FOUR_PROBE_MODEL.md)

After installation, run `python evaluation/run_recheck_20261216_fetcheck.py`. In `4pp_sign_mix` the diagnostic quotient remains near 3.40 cm²/(V·s) while the recommendation is withheld. Inspect the blocking conditions before interpreting a derived mobility. The [literature summary](benchmarks/literature_results.json) provides case-level outcomes. Third-party source archives and local review bundles are excluded.

## How it works

![2P to 4PP workflow](docs/figures/mobility_extraction_workflow.png)

A record supplies curves, geometry, measurement conditions and a source locator. Applicability gates determine whether an extraction is eligible; invalid or missing evidence returns `INVALID DATA`, `INSUFFICIENT DATA` or `NOT APPLICABLE` instead of a guessed correction.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[plot]"
fetcheck self-check
fetcheck assess examples/record_linear.yaml --report report.json --json
fetcheck batch examples/records.csv -o reports/
fetcheck self-check --contract ../hallcheck/SHARED_SCHEMA.md
```

The CLI is deterministic and runs locally. [Record example](examples/record_linear.yaml) · [Report example](examples/report_linear.json) · [Shared OECheck contract](SHARED_SCHEMA.md) · [Python API and reproducibility](CONTRIBUTING.md)

## Scientific scope

- Organic field-effect transistors; other FET families require separate validation.
- Deep-linear gate: $|V_{DS}|/|V_G-V_{th}|<5\%$.
- Effective mobility: $\mu_\mathrm{eff}=r\,\mu_\mathrm{fit}$ (Choi reliability factor).
- Gated 4PP: deep-linear gate, explicit geometry, complete curves and pinch-off checks.
- `reported`, `estimates[]` and `corrected` are separate; an unverified value is never promoted to `corrected`.
- Canonical units: V, A, cm, F cm$^{-2}$ and cm$^2$ V$^{-1}$ s$^{-1}$; disabled missing-value coercion by default.

Implemented from Zhang et al. 2025, [DOI](https://doi.org/10.1002/aelm.202400924), and Choi et al. 2018, [DOI](https://doi.org/10.1038/nmat5035). Companion package: [hallcheck](https://github.com/Yogi01X/hallcheck).

## Device geometry and contact-resistance demonstration

![Static 2P/4PP schematic](docs/figures/fig_device_schematic.png)

Only the 4PP branch contains probe voltmeters. Contact resistance is shown at the electrode/channel interfaces.

![Animated gated 4PP and RC sweep](docs/figures/anim_rc_sweep.gif)

*Synthetic teaching data, not experimental validation: large contact resistance depresses the linear 2P estimate; derivative bias can inflate saturation estimates; gated 4PP remains consistent across the sweep.*

## Validation

| Evidence | Result | Details |
|---|---|---|
| Reference study | 2P linear/saturation $\approx2/5.5$; 4PP $3.4\pm0.2$ cm² V⁻¹ s⁻¹ | [Measured-data benchmark](benchmarks/zhang2025/README.md) |
| Independent raw OFET curves | 7 p/n-channel records; length-series $R_CW=3.62$ kΩ cm | [IIT-Flexterra trial](docs/LITERATURE_TRIAL.md) |
| Independent published figure | Digitized estimate $\mu_\mathrm{lin}=0.758$; reported 0.9; `CAUTION` | [Figure trial](docs/literature_trial/steffens_digitized/) |
| Other literature records | Reported-point checks return `INSUFFICIENT DATA` or `NOT APPLICABLE` where evidence is missing | [All trials](docs/LITERATURE_TRIAL.md) |

Digitized values are estimates, not raw measurements. Source data retain their original licences.

### Agent pilot

Six identical records were assessed once per arm; strict pass requires the correct verdict, corrected field and decisive rationale.

| Arm | Strict pass | Component pass |
|---|---:|---:|
| Blank Agent | 1/6 | 6/18 |
| Simple Prompt | 2/6 | 11/18 |
| OECheck SKILL | 6/6 | 18/18 |

This single-run pilot is not a stable model-level effect or a benchmark against a same-task public SKILL. Inputs, expected answers, raw outputs and scorer are in [docs/agent_evaluation](docs/agent_evaluation/); discussion and attribution are in [VALUE_AND_EVALUATION.md](docs/VALUE_AND_EVALUATION.md).

## Regenerate figures

```bash
python -m pip install -e ".[plot,test]"
python examples/make_mobility_workflow.py
python examples/make_overview_flow.py
python examples/make_readme_schematic.py
python examples/make_readme_anim.py
python -m pytest tests -q
```

PNG/PDF/SVG exports and regenerating scripts are versioned. Synthetic data are labelled and excluded from the reference benchmark. GUI figure editors are optional and not required for tests or command-line use.

## License and citation

MIT-licensed software. See [CITATION.cff](CITATION.cff) and cite Zhang et al. when using the implemented scientific framework. Development used the [Bohr platform](https://www.bohrium.com) (DeepModeling) for scientific computing and validation.
