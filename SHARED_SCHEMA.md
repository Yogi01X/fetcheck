# OECheck contract 0.2.0

The database hosts independently versioned physics checks. Each plugin consumes one
record and returns one strict JSON report. Multiple plugins may support the same
technique. New techniques do not require changes to the host's dispatch code.

## Input

Canonical records carry `schema_version: "0.2.0"`, a stable `record_id`, `source`
(DOI plus figure/page/data location where available), `measurement.technique`,
`reported`, and technique-specific data. FET uses `device.geometry`,
`device.gate_capacitance_F_cm2`, `measurement.bias.drain_V`,
`curves.transfer_linear/transfer_saturation/transfer_4pp` and `analysis_options`.
Hall uses `hall.RH_m3_C`, `hall.structure_A` or an explicitly chosen density/preset.

Legacy 0.1 aliases are accepted for migration. Conflicting aliases are invalid.
Missing values are null, not zero or NaN. Split sweep branches before assessment.
FET geometry is in cm; capacitance F/cm^2; Hall coefficient m^3/C; lattice lengths
angstrom; density cm^-3. Signed raw voltages and currents must be retained.

## Applicability

FET requires caller-justified `analysis_options.gca_valid: true`. Linear extraction
also requires `carrier_type: "hole"|"electron"`, threshold_V and an explicit
fit_range_V. The valid accumulating, deep-linear points are retained. No
reference-device voltage range is silently substituted. The default ratio 0.05
is a documented conservative policy and is configurable; no fixed material
pinch-off field is applied unless the caller supplies `pinchoff_field_V_mm`.
For 4PP supply probe_distance_cm and probe potentials. Optional per-point
`probe_saturation` evidence excludes flagged points. Static probe checks do not
prove bias independence. `bias_series` supplies matched multi-bias evidence.

Hall requires explicit `carrier_type`, `transport_regime: "metallic"|"near_metallic"`
and `band_model: "q1d_single_band"` for a recommendation. Hopping or incompatible
bands are not applicable. Above-half continuation needs `allow_above_half: true`.
A negative Hall coefficient is not inherently a failure. One charge per site is
the reference half filling, not a universal material upper bound. Optional
`max_charge_per_site` is material-specific and must be independently justified.

These fields are caller-supplied model assumptions, not automatic proof. Supply
their evidence in source/analysis_options and retain it in database provenance.

## Report

Every check has a stable namespaced ID, rule_version, target, required flag,
severity, value, detail and evidence. Severity vocabulary stays OK/NOTE/WARN/FAIL.
A check can target input, model applicability, a conventional extraction, a
measurement or a model estimate; failure of one extraction is not failure of
the experiment.

Report dimensions are input_validity (VALID/MISSING/INVALID), applicability
(APPLICABLE/UNKNOWN/NOT_APPLICABLE), completeness and verdict:

- INVALID DATA: malformed/non-finite input; never recommended.
- NOT APPLICABLE: supported model does not apply.
- INSUFFICIENT DATA: missing required input or applicability unknown.
- UNRELIABLE: an evaluated criterion failed, with its exact target retained.
- CAUTION: warning or an incomplete required check.
- PASS: applicable, valid, with estimates and completed required checks.
- ERROR: host isolated an unexpected plugin failure.

`estimates[]` keeps all model/method outputs, each with units, assumptions,
eligibility, valid window, uncertainty, method and original-value reference.
`recommended_estimate_id` identifies an eligible estimate; `corrected` is its
compatibility alias. It never contains an unchanged unverified reported value.
FET apparent fits are retained but not recommended as intrinsically corrected.
Reliability-adjusted effective mobility is not contact-corrected intrinsic mobility.

The provenance block stores input_sha256, package/ruleset versions and configuration.
Store the original record and every report version. Never overwrite old reports.

## Plugin interface

A plugin exports a dict containing name, version, schema_version, techniques
(tuple/list of supported technique strings), and assess (callable record -> report).

Register with `[project.entry-points."oecheck.checks"]` in pyproject.toml, or call
`Registry.register(descriptor)` explicitly. Discovery is explicit because entry
points execute installed code; only install trusted plugins. Duplicate names and
incompatible schema versions are rejected; failures are isolated per plugin and
record. Check `Registry.discovery_errors` rather than ignoring failed imports.

Standalone plugins do not depend on the host package. The small stdlib report helper
and schemas are mirrored into each wheel; the host's parity regression test checks
them together in this workspace. When maintained in separate repositories, release
the same contract revision and run cross-package integration tests before upgrades.

## Adding a check

1. Choose a unique package and namespaced rule IDs; specify its supported techniques.
2. Document scientific assumptions, required evidence, units and rule thresholds.
3. Implement pure assess_record and strict JSON output conforming to bundled schemas.
4. Test missing/invalid/out-of-domain inputs, independent references and batch isolation.
5. Publish the descriptor entry point and pin package/ruleset versions in reports.
6. Install alongside the host and run discovery/dispatch tests; existing plugins need no edit.

See record.schema.json and report.schema.json shipped in each package. Schema
validation checks structure; it does not prove that scientific assumptions are true.

