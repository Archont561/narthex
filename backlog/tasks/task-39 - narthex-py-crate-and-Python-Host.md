---
id: TASK-39
title: narthex-py crate and Python Host
status: Done
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-17T00:00:00Z'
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
- [x] #1 narthex-py exposes run(ir, argv, host) and the Python Host implements call, provide and ask
- [x] #2 Async handlers and providers bridge between Tokio and asyncio without blocking
- [x] #3 Every future is drained before the process exits
- [x] #4 Python exceptions become failures with the same kind and message
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The PyO3 host, owned Tokio/asyncio bridge, invocation-scoped task draining, and exception translation are implemented. Current-source verification: 55 native tests passed, the full Python package suite passed 1399 tests with 2 skipped, strict mypy passed 217 files, and isolated `cargo clippy -p narthex-py -- -D warnings` passed. The repository-wide offline Cargo check remains blocked before compilation by the missing vendored `cliclack`; no TASK-38 release gate is claimed.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
