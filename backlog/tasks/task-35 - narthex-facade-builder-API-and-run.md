---
id: TASK-35
title: 'narthex facade: builder API and run()'
status: Done
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-22T00:00:00Z'
labels:
  - rust
  - api
milestone: m-3
dependencies:
  - TASK-34
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 35000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Rust authors need an API before the macros exist, and the macros will expand to it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 App::builder registers commands, providers and middleware
- [x] #2 narthex::run returns an ExitCode
- [x] #3 The reference app defined with the builder passes the suite
- [x] #4 The builder is the target of the macro expansion
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The facade builder, runner, and reference-app tests are implemented.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
