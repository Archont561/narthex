---
id: TASK-87
title: Add tests for Cell decode malformed-tag edge cases
status: Done
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - conformance
  - testing
milestone: m-7
dependencies:
  - TASK-86
documentation:
  - backlog/decisions/decision-10 - Canonical-formatting-for-parity.md
  - backlog/milestones/m-7 - m7-v0-2-hardening-and-documentation.md
priority: high
type: testing
ordinal: 75100
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The render fixtures in `crates/narthex-core/tests/fixtures/render/cases.json`
exercise only well-formed tags: the three `$bytes` cases use valid 0-255
octets (`[104,105]`, `[104,195,169,108,108,111]`, `[255,65]`) and `$float` is
only tested with `nan`, `inf`, and `-inf`. The panic and truncation paths that
TASK-86 closes have no coverage, so a regression that reintroduces them would
pass the suite. This task pins the graceful-handling behavior TASK-86 introduces
so the renderer's boundary contract is explicit and tested.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add cases that decode `$bytes` given a non-array value, a
  non-integer element, and an out-of-range octet, asserting the refusal or
  degradation TASK-86 defines -- not a panic.
- [ ] #2 Add a case that decodes `$float` given an unknown name, asserting the
  refusal or degradation TASK-86 defines -- not a panic.
- [ ] #3 Keep the existing well-formed-tag cases green, so the new cases
  document the boundary without weakening the current contract.
- [ ] #4 The cases run in the existing render gate (`crates/narthex-core/tests/render.rs`
  and its fixture loader), not in a separate ad-hoc test.
<!-- AC:END -->

# Reconciliation

Done. Four malformed-tag cases were added to `RENDER_VALUES` in
`crates/narthex-core/tests/fixtures/render_fixtures.py` and the fixtures were
regenerated: `bytes-not-array` (`{"$bytes":"not-an-array"}`),
`bytes-non-integer-element` (`{"$bytes":[1.5]}`),
`bytes-out-of-range` (`{"$bytes":[300]}`), and `float-unknown-name`
(`{"$float":"seven"}`). TASK-86 chose degradation to `Cell::Record`, so each
expected value is the record form of the raw JSON -- `bytes-out-of-range`
preserves `300` rather than truncating it to `44`. The cases run in the
existing fixture-driven render gate (`crates/narthex-core/tests/render.rs` and
its loader, AC #4), not an ad-hoc test. The well-formed-tag cases stay green
(AC #3); a freshness re-check confirmed `render/cases.json` and
`format/cases.json` match the generator exactly with no extras. The fixtures
were regenerated with the live Python reference (`render_fixtures.write_all()`),
so the expected bytes are the real Python output, not hand-computed. The Rust
suite runs in CI `validate / gate` (no local Rust toolchain in this
environment).
