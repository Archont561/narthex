---
id: TASK-34
title: 'narthex-core: policy, DI, middleware, pipeline, Host trait'
status: To Do
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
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
The remaining stages need the Host SPI, and in 0.2 that SPI is the PyO3 seam itself: every call, provide and ask crosses into Python through the binding. It is therefore designed for the GIL and for Python-owned futures from the start, not retrofitted when the binding arrives.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The Host trait covers call, provide and ask, and each crossing holds the GIL for the duration of the Python call
- [ ] #2 The DI graph resolves, caches and cleans up in the same order as Python
- [ ] #3 Middleware order and short-circuiting match
- [ ] #4 The pipeline is core-owned with a pluggable executor, and the Python host is one executor among those the core accepts
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet. The description and criteria above are rewritten for
the PyO3 shape.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
