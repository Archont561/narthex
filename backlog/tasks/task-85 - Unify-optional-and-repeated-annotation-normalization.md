---
id: TASK-85
title: Unify optional and repeated annotation normalization
status: Done
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - rust
  - refactor
milestone: m-6
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: task
ordinal: 11000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The application-owned conversion review found separate optional-union and
repeated-item normalization in `crates/narthex/src/app.rs` and
`crates/narthex-core`. The binder also recognizes only an outer generic as a
sequence, so `list[T] | None` is treated as a scalar and can bypass the
registered item converter. This is a `core-dry` / `core-single-source` finding
with an observable conversion-parity impact.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Share optional-union and repeated-item annotation normalization between the core binder, policy, and Rust facade.
- [x] #2 Prove through the public `Native`/`run_with` seam that every token of an optional repeated input uses the registered converter and reaches `FromValue`.
- [x] #3 Preserve the IR and `Host` SPI, and keep the focused Rust converter and library/integration suites green.
<!-- AC:END -->

# Reconciliation

Implemented `argv::ConversionType` as the single annotation-normalization
query. The binder, policy, built-in item conversion, and Rust facade now use
it; built-in scalar and item conversion use the same query, while the IR
document and `Host` SPI are unchanged.

The public `Native`/`run_with` regression failed before the fix with
`expected list, found "24.5"` on the second token and passes after it, with
both values converted and read through `FromValue`.

Verified in the isolated offline Rust workspace: core and facade
library/integration tests, all three facade feature modes, Rust lint checks with
`-D warnings`, formatting, and `git diff --check` passed. The full Pixi task
graph was not run because `pixi` is unavailable; documentation tests could not
run because the isolated toolchain has no `rustdoc`.
