---
id: TASK-14
title: Errors and exit codes
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - errors
milestone: m-1
dependencies:
  - TASK-5
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 14000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The failure taxonomy has to be applied consistently so that scripts and goldens can rely on it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every failure kind maps to its exit code
- [x] #2 Messages follow the error:, hint: and caused by: templates on stderr
- [x] #3 Under --format json the error is a JSON object on stderr
- [x] #4 A user-defined error class can set a code and an exit code that does not collide with the framework categories
<!-- AC:END -->

# Reconciliation

`core/errors.py`: typed errors with `kind` and `exit_code`, and `output/failures.py` for the lines.
