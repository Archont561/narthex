---
id: TASK-9
title: Build the scenario and stage runners
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-18T00:00:00Z'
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
| #1 reports exit code, stdout, stderr **and manifest** | **not built, by decision** | the three channels are recorded for 104 goldens; the manifest is not. Its destination was the parity line (task 37), dropped with the Rust port (decision-27), and the app already prints the document (`narthex manifest`) -- adding the field would re-bake every golden for it |
| #2 stage fixtures without a full app | **not built, by decision** | nothing exists; the fixture format was task 8, collapsed into 47, and 47 stays unstarted by design -- its trigger is a port author asking, and decision-27 removed the port |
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

Both places those two criteria pointed have since closed: the parity line (task 37) was
dropped with the Rust port, and decision-27 means no port author will ever ask for a
stage runner. The task therefore closes **Done** -- #3 and #4 as built, #1 and #2 as
reconciled-not-built in the table above.

*(2026-12-18: decision-28 reopened the port, and with it task 37 and the stage fixtures
task-30 and task-31 name. The table above is the record of the decision-27 interval;
the follow-up to #2 lives in m-3. This task stays Done.)*
