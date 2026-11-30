# Business value, solution, evidence, and attribution

## 1. Business value

### Problem and why it matters

A mobility value in a paper is not automatically a comparable material property. It may be a two-probe apparent value distorted by contact resistance, a derivative distorted by gate-dependent mobility, a fit outside its valid bias regime, or a number that cannot be audited because curves and geometry are absent. A database that stores only the final scalar can therefore produce false material rankings while appearing complete.

`fetcheck` addresses the ingestion-time question: **what can be certified from this record, under which physical model, and what corrected estimate—if any—is eligible for downstream use?** It preserves the reported value rather than overwriting it, refuses unsupported corrections, and exposes the checks needed for human review.

### Intended users

| user | practical use |
|---|---|
| Organic-electronics database curators | Batch assessment, stable verdicts, corrected-value eligibility, provenance, and input hashes. |
| FET researchers | Re-extract 2P/4PP mobility, inspect deep-linear and saturation windows, and compare apparent with effective mobility. |
| Reviewers and literature-data annotators | Inspect decisive flags and source links in one dashboard instead of interpreting isolated scalars. |
| Agent/workflow developers | Delegate deterministic calculations and evidence gates to a tool instead of asking a language model to invent formulas or verdicts. |

The package is not an OECT analyzer, instrument-control program, or device-performance predictor. No time or cost saving is claimed yet because those quantities have not been measured.

## 2. Solution and core design

The solution is a deterministic, evidence-preserving pipeline rather than a language-model score:

1. **Normalize the record.** Retain signed curves, geometry, units, source location, scan branch, and caller-supplied assumptions.
2. **Calculate method-specific estimates.** Keep 2P apparent mobility, reliability-adjusted effective mobility $\mu_\mathrm{eff}=r\mu_\mathrm{fit}$, and gated 4PP Hofstein mobility distinct.
3. **Gate applicability and completeness.** Check GCA validity, carrier convention, threshold, fit range, the configured deep-linear condition, and available probe evidence.
4. **Separate observation from recommendation.** `reported`, `estimates[]`, and `corrected` are different fields. An unverified reported value never becomes `corrected`; missing evidence is not treated as zero uncertainty.
5. **Retain auditability.** Stable check IDs, rule targets, package/ruleset versions, configuration, and input hashes are stored in each report.
6. **Add figure QA only when raw data are unavailable.** Axis calibration, legend identity, extraction metadata, and source-versus-replot checks precede digitized-value assessment.

The agent layer supplies orchestration and instructions; the numerical core and verdict logic remain executable Python. This separation prevents fluent prose from substituting for a calculation or applicability gate.

## 3. Observed effects

### 3.1 Real-data and literature cases

| evidence | observed result | interpretation and limit |
|---|---|---|
| Zhang 2025 Cambridge Apollo raw data: 16 monotonic branches | At $V_G=-40$ V, all six predefined $|V_{DS}|=1.2,3,6$ V branches fall within the article's $3.4\pm0.2$ cm² V⁻¹ s⁻¹ reference interval (observed range 3.3408–3.4480). Six 12/18 V branches are rejected by the configured field screen. | End-to-end reference-study validation with pinned source hashes and no smoothing to force agreement; not independent cross-material validation. [Zhang 2025](https://doi.org/10.1002/aelm.202400924) [Apollo dataset](https://doi.org/10.17863/CAM.120081) |
| Independent IIT-Flexterra raw OFET sweeps | The p-type low-bias branch gives $\mu_\mathrm{app}=0.059$ and $\mu_\mathrm{eff}=0.058$ cm² V⁻¹ s⁻¹ with CAUTION; the $-5$ V “linear” extraction is UNRELIABLE because its deep-linear gate fails; saturation records without a plateau are refused. | Demonstrates raw-data ingestion and bias-regime gating on data unrelated to the framework study. [IIT-Flexterra dataset](https://doi.org/10.5281/zenodo.17701094) |
| IIT-Flexterra contact-length series | Contact-series extraction gives intrinsic $\mu=0.066$ versus 2P apparent $0.059$ cm² V⁻¹ s⁻¹ (+12%) and $R_CW=3.62$ kΩ cm. | An independent contact-resistance cross-check, not a universal correction factor. |
| Steffens 2025 published figure, digitize-then-check | Digitized re-extraction gives 0.758 versus the article's 0.9 cm² V⁻¹ s⁻¹ (−16%), with $r=0.786$ and CAUTION. Legend identity and source/replot QA are retained. | Supports approximate figure recovery and evidence-gated ingestion; raster estimates do not replace raw data. [Steffens 2025](https://doi.org/10.1021/acsami.5c17364) |
| Metadata-only external papers | Examples return NOT APPLICABLE when GCA is excluded and INSUFFICIENT DATA when curves or geometry are absent. | The practical gain is refusal of unsupported certification, not an invented correction accuracy. |

Full records and reports: [external literature trial](LITERATURE_TRIAL.md) and [measured benchmark](../benchmarks/zhang2025/README.md).

### 3.2 Synthetic boundary implementation tests

The [36-case deterministic boundary evaluation](../evaluation/run_boundary_evaluation.py) ([expected/actual scores](../evaluation/boundary_scores.json)) covers valid 2P/reliability numerics, deep-linear and mid-bias boundaries, GCA applicability, invalid/missing inputs and units, gated 4PP/probe/pinch-off behavior, and multi-estimate eligibility. It currently passes 36/36 with zero false acceptances, false refusals, or numerical regressions. Replay with `PYTHONPATH=src python evaluation/run_boundary_evaluation.py --check`. **These forward-generated synthetic cases are implementation tests, not independent scientific validation.**

### 3.3 Agent comparison: actual single-run pilot

Six identical records were assessed by a blank agent, a two-sentence domain prompt, and an explicitly loaded local OECheck skill calling the actual packages. Each record required the correct verdict, corrected-field decision/value, and decisive rationale.

| arm | strict records | strict accuracy | component score |
|---|---:|---:|---:|
| Blank agent, no SKILL | 1/6 | 16.7% | 6/18 (33.3%) |
| Simple two-sentence prompt | 2/6 | 33.3% | 11/18 (61.1%) |
| Explicit OECheck SKILL | 6/6 | 100% | 18/18 (100%) |

The observed absolute strict-accuracy gains are **+83.3 percentage points over the blank agent** and **+66.7 percentage points over the simple prompt**. Inputs, raw outputs, answer key, scorer, and arm restrictions are preserved in [the agent pilot](agent_evaluation/README.md).

These numbers are **one six-record run**, not a stable model-level uplift. No confidence interval, runtime gain, or token-cost gain is claimed. A confirmatory study needs at least five independent runs per arm and preregistered scoring.

### 3.4 GitHub alternatives and innovation boundary

A targeted search did not identify a public SKILL performing the same end-to-end FET/Hall reliability audit. Therefore no numerical “Top SKILL uplift” is claimed. The closest projects address different parts of the workflow:

- `ofet_agent` extracts OFET parameters and provides fabrication/optimization assistance; it is a domain-adjacent agent, not the same reliability-audit skill. [YajingSun-Group/ofet_agent](https://github.com/YajingSun-Group/ofet_agent)
- `scientific-plot-digitizer` recovers approximate XY data with calibration and QA replots; it is complementary to digitize-then-check, not a source of FET applicability verdicts. [huangjn58/scientific-plot-digitizer](https://github.com/huangjn58/scientific-plot-digitizer)
- OFET-Database provides a process–property literature table; fetcheck is designed to attach audit fields rather than replace that database. [Imperssonator/OFET-Database](https://github.com/Imperssonator/OFET-Database)

The engineering innovations relative to those adjacent functions are the explicit applicability/completeness gates, separation of extraction-method failure from measurement failure, corrected-value eligibility, stable namespaced checks, and end-to-end provenance. This is a **functional comparison**, not a measured accuracy ranking. A fair numerical comparison should use a shared digitization subtask and report end-to-end capability coverage separately.

## 4. Originality, references, and acknowledgements

### Original engineering in this repository

The OECheck record/report schema, verdict and eligibility logic, namespaced checks, CLI/batch interfaces, provenance handling, independent-data adapters, literature dashboard, figure assets, and integration workflow were implemented for this project by Yongyi Gao and OECheck contributors. The local OECheck skill working copy is an original orchestration layer around these packages. These engineering contributions do not claim ownership of the underlying physics. The opening overview's navy-gradient, dotted-field, rounded-card and line-icon visual language is adapted from the companion [Organic Thermoelectric Database](https://github.com/Yogi01X/organic-thermoelectric-database) project.

### Scientific framework used

- Gated four-probe/Hofstein extraction, contact-resistance analysis, and the reference-device framework: Youcheng Zhang et al., *Advanced Electronic Materials* (2025). [DOI 10.1002/aelm.202400924](https://doi.org/10.1002/aelm.202400924)
- Reliability factor and reliable FET mobility reporting framework: Choi et al., *Nature Materials* (2018). [DOI 10.1038/nmat5035](https://doi.org/10.1038/nmat5035)

### Data and adjacent-work acknowledgements

The Cambridge Apollo data are used under CC BY 4.0 with source hashes retained. The IIT-Flexterra Zenodo collection is credited to the IIT Krahne lab/Flexterra samples, with curation by S. Bamford, under CC BY 4.0. The Steffens figure and all other literature values remain attributed to their original authors through record-level DOI and source locations.

NumPy, Matplotlib, Pillow, pytest, and jsonschema are dependencies or development tools, not sources of the scientific rules. No third-party project listed above is presented as OECheck code, and no performance claim is attributed to those authors. The software is MIT licensed; the scientific papers and datasets must still be cited separately. Development support from the Bohr platform (DeepPotential) is acknowledged in the repository README.
