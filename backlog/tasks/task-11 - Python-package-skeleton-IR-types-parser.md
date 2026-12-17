---
id: TASK-11
title: 'Python package skeleton: IR, types, parser'
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - core
milestone: m-1
dependencies:
  - TASK-2
  - TASK-3
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 11000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The walking skeleton starts with the parts every later stage depends on: the IR dataclasses, the type system and the argv parser.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 ir.py round-trips the IR to and from JSON and validates against the schema
- [x] #2 types.py parses, validates and formats every v0 type and passes the stage fixtures
- [x] #3 parser.py tokenises and binds argv for one command with an option and a positional and reports provenance
- [x] #4 Unknown options and invalid values produce the specified usage and validation errors
<!-- AC:END -->

# Reconciliation

`narthex/` is a package with an IR (`core/serialize.py`), an annotation-driven type system (`core/reflections`/`conversion/`) and a parser (`runtime/argv/`).
