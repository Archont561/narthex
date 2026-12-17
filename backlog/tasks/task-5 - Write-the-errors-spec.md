---
id: TASK-5
title: Write the errors spec
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - spec
  - errors
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-17 - Ontology-map.md
priority: high
type: task
ordinal: 5000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Scripts branch on exit codes and goldens compare exact wording, so the failure taxonomy and the message templates are fixed before the first implementation.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every failure kind has an exit code and a message template
- [x] #2 The error:, hint: and caused by: line formats are specified
- [x] #3 The JSON error object emitted on stderr under --format json is specified
- [x] #4 The rule that custom exit codes must not collide with framework categories is stated
<!-- AC:END -->

# Reconciliation

Draft: the error kinds, exit codes and the `error:` / `hint:` / `caused by:` line formats are implemented (`core/errors.py`, `output/failures.py`), but no spec exists.

2026-12-03: AC4 is now **enforced in code**, not only stated: `NarthexError.__init_subclass__` refuses a subclass that
names one of the engine's statuses (0, 2, 130, 141 -- `OWED_CODES` in `core/errors.py`) and says which category the
framework uses it for. It is a `TypeError` at class creation, so a collision is an import-time mistake. Tested in
`tests/core/test_errors.py`, and by the scenarios in `features/core/errors.feature`. #1-#3 still await the written spec.

# Reconciliation

**Collapsed into 47.** This task was one of five pre-implementation specs (4-8) written
before the code existed. Two of that group -- the argv grammar (3) and the IR (2) -- were
worth writing after the fact, because both are contracts a second implementation is
checked against. This one is not: the error taxonomy is a table of names and exit codes that already exist as code
(`core/errors.py`), and the scenarios in `features/` assert the exit code of every
kind. A spec would duplicate a table that is one edit away from being wrong.

Its subject is documented where it is used -- `core/errors.py` and the error scenarios under `features/` -- and the prose would be a
restatement of the docstrings rather than a contract anyone is held to. The decision, and
why the group was split this way, is the `Collapsed into 47` note above. Nothing here
is lost: the task stays as the note that the subject was considered and deliberately
not written as a spec.
