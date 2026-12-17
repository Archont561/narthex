---
id: TASK-13
title: Help renderer
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - help
milestone: m-1
dependencies:
  - TASK-4
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 13000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Help is generated from the IR at every level, and its goldens are among the first to be frozen.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Root, group and command help match the help layout spec at 80 columns
- [x] #2 Options show short name, type, default, environment variable and possible values
- [x] #3 Secret parameters never appear in help
- [x] #4 Help is produced without constructing any provider
<!-- AC:END -->

# Reconciliation

`output/help.py` and the built-in templates; `narthex <cmd> --help` on every command.
