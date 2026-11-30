# Agent-comparison pilot

Date: 2026-11-30. This is a **single-run, six-record pilot**, not a statistically powered model evaluation. Its purpose is to test whether deterministic domain instructions change end-to-end audit behaviour on identical inputs.

See [PROTOCOL.md](PROTOCOL.md) for the retrospective-pilot boundary, six task buckets, fixed conditions, metrics, repeat requirements, paired analyses, and run-record provenance.

## Arms

All three arms received the same six input JSON files, output schema, allowed verdict vocabulary, and 5% numerical tolerance for eligible corrected values. The same agent deployment was used through independent subagent runs; the exact provider-side model identifier was not exposed.

- **Blank agent:** no SKILL; forbidden from using or reading fetcheck/hallcheck, their source, examples, documentation, or existing reports. General scientific knowledge and NumPy were allowed.
- **Simple prompt:** the same restrictions, plus only these two sentences: “You are an expert in organic FET and Hall reliability. Check model applicability, missing evidence, contact resistance, extraction bias, and Q1D band filling; never produce a corrected value without sufficient evidence.”
- **OECheck skill:** explicitly read a local `oecheck-literature-audit/SKILL.md` working-copy snapshot (SHA-256 `6345313B2A18082D2FCD1903DD86F09DBA12FEF933EB69B668A23CC2F297F53B`) and ran the actual packages at fetcheck `914eaea` and hallcheck `ddfe865`. Existing literature-trial reports and the answer key were forbidden; tool outcomes could not be manually overridden.

The skill working copy was explicitly loaded for this pilot; it was not installed or published as a host-discovered skill. Raw outputs are preserved in `outputs/`.

## Tasks and scoring

The six cases are: valid low-bias FET with reliability adjustment; mid-bias FET outside the deep-linear window; FET with GCA explicitly inapplicable; high-filling PBTTT Hall point with an eligible Q1D correction despite an UNRELIABLE conventional extraction; PEDOT without structure parameters; and PBTTT with a 1.46× conventional-density overestimate.

Each record receives three binary components:

1. exact verdict;
2. corrected field correctness: null when certification is forbidden, or correct quantity/unit/eligibility and a value within 5% of the reference report;
3. a rationale naming the decisive evidence.

A **strict record pass** requires all three components. Run:

```shell
python docs/agent_evaluation/score.py docs/agent_evaluation/outputs/blank.json
python docs/agent_evaluation/score.py docs/agent_evaluation/outputs/simple_prompt.json
python docs/agent_evaluation/score.py docs/agent_evaluation/outputs/oecheck_skill.json
```

During first scoring, the answer key's Kang `record_id` missed the `_hall` suffix and the rationale matcher omitted the `deep_linear` spelling. Both scorer issues were corrected without changing any agent output.

## Observed results

| arm | strict records | strict accuracy | component score | component accuracy |
|---|---:|---:|---:|---:|
| Blank agent | 1/6 | 16.7% | 6/18 | 33.3% |
| Simple prompt | 2/6 | 33.3% | 11/18 | 61.1% |
| OECheck skill | 6/6 | 100% | 18/18 | 100% |

Within this pilot, the absolute strict-accuracy gain is **+83.3 percentage points over the blank agent** and **+66.7 points over the simple prompt**. The corresponding component-score gains are +66.7 and +38.9 points.

Observed baseline errors included accepting apparent 2P mobility as PASS rather than applying the reliability adjustment, using UNRELIABLE where the model was NOT APPLICABLE, using conventional Hall density instead of the Q1D estimate, and withholding an eligible Q1D correction after flagging the conventional extraction. These are task-specific observations, not universal properties of any model.

## What is not established

The pilot does not estimate run-to-run variance, confidence intervals, time savings, token cost, or performance on unseen materials. A confirmatory evaluation should preregister the tasks and scoring, use at least five independent runs per arm, report every run rather than only aggregate accuracy, and keep model/version, prompts, tool versions, latency, and token counts fixed or explicitly recorded.

No percentage is claimed against a “GitHub Top SKILL”: the targeted search did not identify a public SKILL performing the same FET/Hall reliability-audit task. Adjacent digitization skills and OFET agents must first be compared on a shared subtask; end-to-end feature coverage should be reported separately from numerical accuracy.
