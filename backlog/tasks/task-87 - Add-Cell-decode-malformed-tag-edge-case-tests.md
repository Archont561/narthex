---
id: TASK-87
title: Add tests for Cell decode malformed-tag edge cases
status: To Do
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

Not started. The cases belong with the existing fixture-driven render suite so
they diff against the same reference bytes the current cases use. If TASK-86
chooses to degrade a malformed tag to `Cell::Str`, the expected bytes for each
new case are the text form of the raw JSON; if it refuses, the expected result
is the framework's refusal record. The two tasks must agree on which before the
expected values are written.
