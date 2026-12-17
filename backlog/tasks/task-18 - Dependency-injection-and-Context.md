---
id: TASK-18
title: Dependency injection and Context
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - di
milestone: m-2
dependencies:
  - TASK-17
  - TASK-7
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 18000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Providers and the request context are what make the library different from a parser. They come with guarantees that have to be tested.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A provider is resolved once per invocation and cached by type
- [x] #2 Cleanup runs in reverse order, including when the handler raises
- [x] #3 Nothing is constructed for help, version, usage errors or manifest
- [x] #4 A missing provider or a cycle fails at registration with a clear message
- [x] #5 Context exposes env, cwd, terminal, logger, cancel, state and provenance
<!-- AC:END -->

# Reconciliation

`Depends`, `AppContext`, `get_settings` / `get_host` / `get_shell` / `get_agent`, and `dependency_overrides`. `features/runtime/dependencies.feature`.
