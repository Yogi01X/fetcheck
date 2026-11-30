# Changelog

## Unreleased

- Add reproducible run-level records for the retrospective Agent pilot and a
  separate protocol for future preregistered, repeated comparisons.
- Enforce report-envelope validation whenever a report is finished.

## 0.2.1 — 2026-11-22 (coordinated release candidate)

- Fix literature-trial dashboard record/report pairing across subdirectories.
- Keep computed candidates for audit but mark them ineligible until input and
  model applicability are valid.
- Add regression coverage for dashboard pairing and recommendation eligibility.

## 0.2.0 — 2026-11-20 (local development revision)

- Add independent input-validity, applicability and completeness dimensions.
- Require explicit GCA applicability, carrier convention, threshold and fit range.
- Accept canonical schema and legacy aliases; reject conflicting aliases.
- Gate linear points and 4PP probe windows; connect multi-bias/probe checks.
- Retain multiple estimates; never copy an unverified reported value to corrected.
- Label reliability-adjusted estimates effective_mobility, not intrinsic mobility.
- Treat missing reporting as NOTE and small geometry as a risk, not proof of failure.
- Isolate malformed batch entries and enforce finite strict JSON reports.
- Add versioned JSON schemas and the oecheck.checks plugin descriptor.
- Ship self-contained synthetic examples and installed-wheel regression tests.

Breaking semantics: corrected is nullable more often; verdict adds INVALID DATA,
NOT APPLICABLE and ERROR. Stable namespaced IDs replace record-layer R identifiers.
Old explicit input aliases are accepted for migration. Raw numerical helper APIs
remain conditional calculations; database callers should use assess_record.
