---
id: TASK-12
title: Registry and introspection
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - core
milestone: m-1
dependencies:
  - TASK-2
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 12000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The IR has to be produced from Python signatures and annotations without wrapping the handler, so that a command stays a plain callable.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 @command registers metadata and returns the function unchanged
- [x] #2 `inspect.signature` and `get_type_hints` produce the IR for every parameter kind
- [x] #3 The runtime calls handlers with keyword arguments
- [x] #4 *args and **kwargs are rejected with a clear error
<!-- AC:END -->

# Reconciliation

`core/codecs.py` (`Codecs`), `core/conversion/converter.py` (`Converter`), the command tree (`core/tree.py`) and the `ir` / `commands` toolchain commands.
