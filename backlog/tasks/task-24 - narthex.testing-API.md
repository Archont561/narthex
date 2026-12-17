---
id: TASK-24
title: narthex.testing API
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - conformance
milestone: m-2
dependencies:
  - TASK-17
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 24000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The harness that runs scenarios is also the public API authors use in their own tests.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 run(app, argv, env, tty) returns exit code, stdout and stderr
- [x] #2 Providers can be replaced with fakes for a test
- [x] #3 Time, identifiers and terminal width can be fixed for deterministic tests
- [x] #4 The API is used by the conformance runner itself
<!-- AC:END -->

# Reconciliation

`narthex/testing/`: `run(app, *argv, stdin, env, interactive, cwd, width, replace, clock)` and `Result`. The conformance runner in `tests/conftest.py` *is* `narthex.testing.run`.
