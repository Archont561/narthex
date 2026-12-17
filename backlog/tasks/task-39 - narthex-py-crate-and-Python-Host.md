---
id: TASK-39
title: narthex-py crate and Python Host
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - python
milestone: m-4
dependencies:
  - TASK-38
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: low
type: task
ordinal: 39000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Python engine is replaced by the Rust core through PyO3. The Python API stays the same; only the engine moves.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 narthex-py exposes run(ir, argv, host) and the Python Host implements call, provide and ask
- [ ] #2 Async handlers and providers bridge between Tokio and asyncio without blocking
- [ ] #3 Every future is drained before the process exits
- [ ] #4 Python exceptions become failures with the same kind and message
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
