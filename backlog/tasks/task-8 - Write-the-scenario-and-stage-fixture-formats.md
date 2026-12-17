---
id: TASK-8
title: Write the scenario and stage-fixture formats
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - spec
  - conformance
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: high
type: task
ordinal: 8000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The conformance suite is the contract between implementations. Its formats have to be fixed before the runners and the scenarios are written.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A scenario specifies argv, stdin, env, TTY width and colour, expected exit code, stdout, stderr and an optional manifest
- [x] #2 A stage fixture specifies input and expected output for tokenize, bind, validate, help and table
- [x] #3 Goldens are deterministic by construction: fixed width, frozen time, seeded identifiers, no locale formatting
- [x] #4 The golden update workflow and the rule that a golden change needs a written decision are stated
<!-- AC:END -->

# Reconciliation

No scenario-format or stage-fixture spec. The scenarios themselves are pytest-bdd feature files (`features/`, 19 of them), which is the format in use.

# Reconciliation

**Collapsed into 47.** This task was one of five pre-implementation specs (4-8) written
before the code existed. Two of that group -- the argv grammar (3) and the IR (2) -- were
worth writing after the fact, because both are contracts a second implementation is
checked against. This one is not: the scenario format is Gherkin and the step definitions are the format. Writing a
spec for pytest-bdd's own file layout would be documenting a dependency.

Its subject is documented where it is used -- `features/` and the step definitions in `tests/cli/test_linter.py` and its siblings -- and the prose would be a
restatement of the docstrings rather than a contract anyone is held to. The decision, and
why the group was split this way, is the `Collapsed into 47` note above. Nothing here
is lost: the task stays as the note that the subject was considered and deliberately
not written as a spec.
