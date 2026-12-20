---
id: TASK-67
title: Introduce the cli feature on the metacrate
status: To Do
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
labels:
  - rust
  - api
milestone: m-3
dependencies:
  - TASK-35
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: medium
type: task
ordinal: 67000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The metacrate's executable face -- `run()`, `run_with()`, the `ExitCode`
bridge and the argv entry -- is one cargo feature, default-on, so a plain
`narthex = "0.2"` gives the Python-parity experience while an embedder with
`default-features = false` gets the IR and library surface without process
plumbing. The boundary is drawn as `run()` is born (TASK-35), never
retrofitted: `narthex-core` names no metacrate feature, so the seam stays
one-directional the way decision-28 keeps Python and Rust apart.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `default = ["cli", "macros"]`, and a `default-features = false` build compiles the library surface (IR, builder, Host) with no runner in it
- [ ] #2 `narthex::run`, `run_with` and the `ExitCode` entry exist only under `cli`; both modes appear in the crate docs
- [ ] #3 `narthex-core`'s manifest names no dependency on the metacrate or its features -- the edge is `narthex-tools -> narthex -> core`, never reversed
- [ ] #4 the testing seam consumes `run_with` through the feature rather than around it: one pipeline, no test-only runner
<!-- AC:END -->
