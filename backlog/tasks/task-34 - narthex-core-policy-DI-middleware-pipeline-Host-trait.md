---
id: TASK-34
title: 'narthex-core: policy, DI, middleware, pipeline, Host trait'
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - core
milestone: m-3
dependencies:
  - TASK-32
  - TASK-33
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 34000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The remaining stages need the Host SPI, which is also the boundary the Python binding will use later, so it is designed with that in mind.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Host trait covers call, provide and ask with async disposal
- [ ] #2 The DI graph resolves, caches and cleans up in the same order as Python
- [ ] #3 Middleware order and short-circuiting match
- [ ] #4 The pipeline is core-owned with a pluggable executor
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
