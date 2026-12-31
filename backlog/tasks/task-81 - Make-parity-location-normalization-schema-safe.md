---
id: TASK-81
title: Make parity location normalization schema-safe
status: Done
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - conformance
  - parity
milestone: m-6
dependencies: []
documentation:
  - backlog/milestones/m-6 - m6-release-readiness.md
priority: high
type: task
ordinal: 7000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The parity harness removes `file`, `line`, and `source` recursively from the
`document` channel. That is broader than the declared source-location
difference: it also removes JSON Schema properties and other user-data keys
with those names. A synthetic comparison of a `$defs` property named `line`
changed from `string` to `integer` was reported as identical. A normal app
returning a dataclass with a `line` field can produce that schema, so the
normalization needs a path-aware contract rather than a global key filter.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [x] #1 Restrict location stripping to declaration provenance locations and preserve `$defs.properties`, payload mappings, and other same-named keys.
- [x] #2 Add regression coverage using normal dataclass returns with fields named `file`, `line`, and `source`, including different schema types on the two sides.
- [x] #3 Update `conformance/known-differences.json` and report generation to state the exact normalization scope, then run the focused and full parity gates.
<!-- AC:END -->

# Reconciliation

The audit found that the current 22 pipeline documents contain no `$defs`, so
the existing 22/22 result does not exercise this case. The 68/68 consolidated
report also includes the source-location normalization across all 22 pipeline
document comparisons; it must not be presented as unqualified byte identity.

Structural declaration normalization and the schema-safe regressions are
implemented. The focused parity tests pass, and the repository gate's
`parity-check` and `invoices-parity` legs pass on this tree. The report and
`conformance/known-differences.json` state the declaration-only normalization
scope. Historical consolidated reports remain historical evidence, not release
or toolkit sign-off.
