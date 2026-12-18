---
id: TASK-35
title: 'narthex facade: builder API and run()'
status: To Do
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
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
- [ ] #1 App::builder registers commands, providers and middleware
- [ ] #2 narthex::run returns an ExitCode
- [ ] #3 The reference app defined with the builder passes the suite
- [ ] #4 The builder is the target of the macro expansion
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
