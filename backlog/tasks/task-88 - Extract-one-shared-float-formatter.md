---
id: TASK-88
title: Extract one shared float formatter
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - refactor
  - conformance
milestone: m-7
dependencies: []
documentation:
  - backlog/decisions/decision-10 - Canonical-formatting-for-parity.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: task
ordinal: 75200
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Python `str(float)`/`repr(float)` algorithm is implemented twice in
`crates/narthex-core`: `float_text` in `crates/narthex-core/src/render/format.rs`
backs `Cell::scalar` (record rendering) and `python_float` in
`crates/narthex-core/src/ir/error.rs` backs `repr` in error messages. Both
reproduce the same shortest-round-trip spelling (exponent thresholds at -4 and
16, `+` with two exponent digits) with slightly different code. Each is
independently fixture-tested against Python, so neither is currently wrong --
but the duplication is a latent parity trap: an edit to one and not the other
silently diverges record output from error output, which is exactly the drift
the conformance contract exists to prevent.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Extract one float formatter shared by the renderer and the error
  module, so record rendering and error `repr` cannot drift apart.
- [ ] #2 Prove through the public rendering and error surfaces that a float
  renders identically in a record and in a `repr`, for the boundary values the
  canonical-formatting fixtures already name (including `-0.0`, subnormals, and
  the exponent thresholds).
- [ ] #3 Keep the existing format fixtures and the full Rust suite green, so
  the consolidation is behavior-preserving.
<!-- AC:END -->

# Reconciliation

Not started. This is a `core-dry` / `core-single-source` cleanup: the two
functions are not currently inconsistent, so the task is to make them
structurally unable to become inconsistent, not to fix a live mismatch. The
shared formatter should live beside the canonical-formatting decision
(doc-10) and be the single query both callers use, matching how the annotation
normalization was unified in TASK-85.
