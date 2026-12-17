---
id: TASK-20
title: Async handlers and cancellation
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - core
milestone: m-2
dependencies:
  - TASK-18
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 20000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Handlers may be synchronous or asynchronous, and Ctrl-C has to cancel cleanly rather than leave resources open.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 async def handlers run on an event loop owned by the runtime
- [x] #2 SIGINT cancels the running task, runs cleanup and exits 130
- [x] #3 A second SIGINT exits immediately
- [x] #4 Cancellation during provider cleanup does not leak tasks
<!-- AC:END -->

# Reconciliation

Async handlers run on the caller's loop (`App.ainvoke`, `drive`); `ctx.cancelled` and MCP cancellation are implemented.
