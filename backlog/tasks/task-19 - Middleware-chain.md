---
id: TASK-19
title: Middleware chain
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
priority: medium
type: task
ordinal: 19000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Cross-cutting concerns such as logging and timing wrap every command without touching handlers.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Middleware runs in registration order, outermost first
- [x] #2 Middleware can short-circuit by not calling next
- [x] #3 Middleware can observe or replace the result and raise typed errors
- [x] #4 Middleware does not run for help, version or usage errors
<!-- AC:END -->

# Reconciliation

`before` / `after` hooks on an app and a group, running around every command beneath them. `features/runtime/hooks.feature`.
