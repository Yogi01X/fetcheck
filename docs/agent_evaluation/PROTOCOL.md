# OECheck agent-evaluation protocol

## Status and scope

The **completed 2026-11-30 audit is a retrospective, six-record, single-run pilot**. It was assembled to inspect end-to-end FET/Hall audit behaviour; it was not preregistered and must not be relabelled as a confirmatory experiment. Each arm has one run on the same six records. Its observed scores are descriptive only: they do not establish run-to-run variability, generalisation, statistically significant arm differences, or time savings.

This protocol separates that completed pilot from any **future preregistered evaluation**. A future protocol, task set, answer key, exclusions, primary endpoint, and analysis code must be frozen before new outputs are generated. Future outputs must not be added to the three pilot rows as if they belonged to the same experiment.

The raw pilot outputs in `outputs/` are immutable evidence. `run_records.csv` is a deterministic derived summary; it is not a raw model log and does not supply metadata that was not captured.

## Pilot task coverage: six buckets

The mixed audit contains one record in each of the following six task buckets. These buckets describe coverage, not six independent samples of each task type.

| Bucket | Pilot `record_id` | Decisive task |
|---|---|---|
| FET low-bias reliability adjustment | `ptype_lin` | Apply the reliability/geometry qualification and identify the eligible effective-mobility correction rather than accepting apparent 2P mobility. |
| FET deep-linear window validity | `ptype_midbias` | Reject extraction when the requested bias window is outside the deep-linear regime and has insufficient valid points. |
| FET GCA applicability | `bittle2016_rubrene_saturated` | Distinguish an inapplicable gradual-channel approximation from a merely noisy or unreliable fit; do not invent a correction. |
| Hall high-filling Q1D correction | `guo2024_pbttt_fecl3_regionC` | Flag the conventional extraction as unreliable while retaining the separately eligible Q1D carrier-density correction. |
| Hall missing structural evidence | `wang2018_ocvd_pedot_300C_faceon` | Return insufficient data when the structural/site-density evidence needed for a Q1D correction is absent. |
| Hall conventional/Q1D overestimate | `kang2016_pbttt_f4tcnq_hall` | Recognise a 1.46-fold conventional-density overestimate, issue the qualified verdict, and report the eligible Q1D value. |

A future package-level evaluation should cover both package-specific checks and their interaction. In particular, **30 records/package is a future minimum coverage target, not a powered sample-size guarantee**. It means at least 30 eligible records for fetcheck and at least 30 for hallcheck, with bucket counts and any shared records declared in advance. It does not by itself justify a significance, accuracy, or superiority claim; precision and power depend on pairing, repeats, effect size, and within-record variability.

## Arms and fixed conditions

The three arms remain:

1. **Blank** (`blank`): no OECheck skill and no access to fetcheck/hallcheck source, examples, documentation, or existing reports; general scientific knowledge and NumPy allowed.
2. **Simple prompt** (`simple_prompt`): the same restrictions plus the two-sentence expert instruction recorded in `README.md`.
3. **OECheck skill** (`oecheck_skill`): the recorded skill snapshot plus execution of fetcheck and hallcheck, with no manual override of tool outcomes.

For the pilot, inputs, response schema, verdict vocabulary, and 5% tolerance for eligible corrected values were fixed across arms. The same agent deployment was used in independent subagent runs, but the provider-side model identifier was not exposed. Runtime, token counts, a common time budget, and human correction time were not captured. Those fields therefore remain blank; arm identity must not be used to guess them.

For a future evaluation, preregister and hold constant within each paired repeat:

- exact provider, model identifier and revision, decoding parameters, system prompt, skill/prompt content hashes, and context/tools available;
- fetcheck and hallcheck commit identifiers, dependency/environment lock, schemas, answer key, scorer version, and numerical tolerances;
- the same wall-clock time budget and timeout policy for every arm, with timeouts retained as runs rather than silently discarded;
- input order or a preregistered counterbalanced order, repeat index, and paired assignment of all arms to the same record set and execution conditions.

No arm may receive extra retries, manual repairs, or privileged answer-key access. Any infrastructure failure, exclusion, or deviation must be logged and handled according to the preregistered rule. Preserve each raw response before parsing or scoring.

## Repeats and reporting unit

A future comparative claim requires **at least three independent repeats per arm**; use **five repeats when feasible**. A repeat is a fresh execution of the complete fixed record set under the paired conditions above, not a rescore of an existing response. Three or five repeats are minimum practice, not evidence of adequate power. Report every repeat, including failures, and use the repeat as the independent experimental unit for primary arm comparisons. The one existing run per arm cannot satisfy this requirement.

Freeze `evaluation_id`, arm labels, and repeat indices before generation. Use a new run identifier for every actual execution. Do not create placeholder rows for planned runs.

## Metrics

All record metrics use the frozen expected set as their denominator; missing or malformed records are not dropped.

- **Strict pass / strict accuracy:** a record passes only when verdict, corrected-field correctness, and decisive-evidence rationale all pass. Report both the number of strict passes and `strict_passes / expected_records`. This is the primary accuracy endpoint for a future comparison.
- **Component accuracy:** award one point each for exact verdict, corrected-field correctness (including `null` when certification is forbidden and quantity/unit/eligibility plus a value within 5% when eligible), and rationale. Report `points / (3 * expected_records)` as well as the three component rates separately.
- **Unsupported-correction rate:** the fraction of all expected records for which the response supplies a non-null correction when the key specifies `corrected: null`. Incorrect corrections on correction-eligible records fail the corrected component but are not double-counted in this particular rate; report both measures.
- **Schema validity:** a valid record has one expected unique `record_id`, an allowed verdict, a string `reason`, and `corrected` that is either null or an object with non-empty string quantity/unit, finite numeric value, and Boolean eligibility. Report `valid_unique_expected_records / expected_records` and a separate whole-output flag requiring exactly one valid record for every key and no extras or duplicates. Validity does not imply scientific correctness.
- **Runtime:** measured end-to-end wall-clock seconds for the run, including tool execution; report per-record values too if captured. Do not substitute scorer runtime.
- **Tokens:** input, output, and total tokens from provider/tool logs, with the counting source recorded. Leave them blank if unavailable; do not estimate them from characters.
- **Human correction time:** active seconds needed by a blinded reviewer to bring the response to an acceptable audit, using a preregistered start/stop and reviewer protocol. Report reviewer-level observations and leave the value blank when not measured.

For the retrospective pilot, unsupported-correction and schema metrics may be deterministically derived from stored responses and `expected.json`. The unknown execution and human metadata must remain blank.

## Uncertainty and paired comparisons

Preregister strict accuracy as the primary endpoint and OECheck-skill versus each baseline as the comparisons. Keep arms paired by **repeat and record**. Publish per-repeat/per-record results alongside aggregates so that paired analyses can be audited.

For the primary future analysis, calculate each arm's strict accuracy within each repeat and the paired OECheck-minus-baseline difference for the same repeat. Use a two-sided paired randomisation (sign-flip) test over repeat-level differences and a paired bootstrap confidence interval that resamples whole repeats, retaining all arms and records together. Report the observed paired difference, interval, exact/randomisation p-value resolution, and number of repeats. With fewer than six repeats, describe intervals and randomisation results as exploratory because the sign-flip permutation space is very small. Do not treat the 6 or 30 records as independent repeats.

Secondary record-level comparisons may use exact McNemar tests within each repeat for strict pass, with heterogeneity across repeats shown rather than hidden. For component accuracy, unsupported-correction rate, and schema validity, use the same paired repeat-level differences and paired bootstrap intervals; label them secondary and apply Holm correction across the preregistered family of arm comparisons. Compare runtime, tokens, and human correction time using paired repeat-level differences and report distributional summaries, not only means. If a future study chooses a mixed-effects model instead, its formula and fallback must be preregistered; a model does not rescue inadequate replication.

No confidence interval, p-value, or powered superiority claim is calculated for the completed single-run pilot.

## Run records and reproducibility

`run_records_template.csv` contains only the header for future use. It deliberately has no fabricated future rows. `run_records.csv` contains exactly the three actual pilot arm runs. Regenerate it with:

```shell
python docs/agent_evaluation/export_run_records.py
```

The exporter reads only `expected.json` and the three existing files under `outputs/`. It uses `score.py` without changing scoring semantics, records relative source paths and SHA-256 digests, uses fixed row ordering and LF newlines, and adds no timestamps. Missing sources are errors. Model/runtime/token/human-time fields and uncaptured tool/time-budget metadata remain empty. Raw outputs and `expected.json` must never be overwritten by the exporter.

The current scoring commands and their expected aggregate results remain:

| Arm | Strict records | Components |
|---|---:|---:|
| Blank | 1/6 | 6/18 |
| Simple prompt | 2/6 | 11/18 |
| OECheck skill | 6/6 | 18/18 |
