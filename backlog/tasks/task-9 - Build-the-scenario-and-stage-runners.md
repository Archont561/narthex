---
id: TASK-9
title: Build the scenario and stage runners
status: In Progress
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - conformance
  - python
milestone: m-0
dependencies:
  - TASK-8
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: high
type: task
ordinal: 9000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The runners make the formats executable, so that every later task can be checked against the same harness in both languages.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The scenario runner executes a scenario against an app and reports exit code, stdout, stderr and manifest
- [ ] #2 The stage runner executes stage fixtures without a full app
- [x] #3 An update mode writes goldens and prints a diff
- [x] #4 A failing scenario prints the expected and the actual values
<!-- AC:END -->

# Reconciliation

*Reconciled 2026-12-03, criterion by criterion, against the tree.*

| AC | State | Evidence |
|---|---|---|
| #1 reports exit code, stdout, stderr **and manifest** | **partly** | the three channels are recorded for 104 goldens; **the manifest is not** in a scenario's report |
| #2 stage fixtures without a full app | **no** | nothing exists; `doc-*` fixture format is task 8, collapsed into 47 |
| #3 update mode writes goldens and prints a diff | **yes** | `pytest --update-goldens` writes; a moved golden fails with pytest's expected/actual diff, and `git diff` shows the file |
| #4 a failing scenario shows expected and actual | **yes** | verified with a scenario that asserts the wrong text: the assertion prints both |

The runner is pytest-bdd over `features/` (23 files, 158 scenario titles), driven by
`tests/`; there is no separate runner process, and that is the decision, not an omission
-- the scenario files are the format and pytest is the harness.

**What is left, and why it was not done here:**

- **The manifest in a scenario's report** belongs with the parity work: task 37 diffs
  "stdout, stderr, exit code and manifest" through two implementations, and a golden that
  carried the manifest would double every file for a document the *app* already has
  (`narthex manifest`). It is one field on the recorder when a caller needs it.
- **The stage runner** waits on a user: task 47 says nothing is written until a port
  author asks for it, and a stage runner with no stage fixtures to run is machinery
  ahead of its use.

So this task stays **In Progress** with two criteria open, rather than being closed on
the two that pass.
