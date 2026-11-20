# Contributing

Run `python -m pip install ".[test]"` and `python -m pytest tests -q`.
A PR should identify the numerical or scientific behavior it changes, cite the
equation/source, and include a regression case that fails before the change.

For new rules, provide the applicability regime, units, required evidence,
threshold rationale and a stable namespaced ID. Distinguish a published bound
from an engineering screening policy. Never silently treat information absence
as physical failure or equate a model estimate with a measured quantity.

Test missing fields, finite-domain limits, both carrier conventions where supported,
noise/uncertainty and batch isolation. Validation fixtures must state whether
they are synthetic, reported points, digitized data or raw measurements. Include
source location, transformations, checksum and expected tolerance. Do not label
model-generated curves as experimental validation. Respect dataset attribution.

Keep raw inputs immutable. Preserve old reports when the ruleset changes.
Any field, unit or verdict change requires a schema/migration note and version.
The shared stdlib helper and schemas are mirrored from the OECheck contract;
synchronize them and run host integration tests when editing the contract.

For scientific issues include DOI/equation, minimal input, observed result and
expected result. For implementation bugs include package/Python/NumPy versions
and a minimal reproducer. Please avoid unrelated formatting in scientific fixes.

