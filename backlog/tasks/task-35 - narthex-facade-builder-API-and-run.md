---
id: TASK-35
title: 'narthex facade: builder API and run()'
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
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

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
