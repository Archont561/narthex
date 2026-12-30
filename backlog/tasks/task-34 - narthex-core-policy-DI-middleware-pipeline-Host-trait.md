---
id: TASK-34
title: 'narthex-core: policy, DI, middleware, pipeline, Host trait'
status: Done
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
- [x] #1 The Host trait covers call, provide and ask, and each crossing holds the GIL for the duration of the Python call
- [x] #2 The DI graph resolves, caches and cleans up in the same order as Python
- [x] #3 Middleware order and short-circuiting match
- [x] #4 The pipeline is core-owned with a pluggable executor, and the Python host is one executor among those the core accepts
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The Host SPI, pipeline, and PyO3 crossings are implemented; the description and
criteria above are scoped to that implementation.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
