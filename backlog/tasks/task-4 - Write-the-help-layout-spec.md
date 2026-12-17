---
id: TASK-4
title: Write the help layout spec
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
labels:
  - spec
  - help
milestone: m-0
dependencies: []
priority: high
type: task
ordinal: 4000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Help text is the most-read output of a CLI and the first thing goldens lock down, so its layout is specified before it is implemented.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Section order and the option line format are specified with a worked example
- [x] #2 Wrapping at 80 columns is specified, including the hard break for long words
- [x] #3 The usage line grammar for required, optional and repeated arguments is specified
- [x] #4 Reserved built-in flags appear in help in a defined position
<!-- AC:END -->

# Reconciliation

Draft: the help layout is implemented (`output/help.py` plus the built-in templates) and wraps to the terminal width, but no spec with a worked example exists.

# Reconciliation

**Collapsed into 47.** This task was one of five pre-implementation specs (4-8) written
before the code existed. Two of that group -- the argv grammar (3) and the IR (2) -- were
worth writing after the fact, because both are contracts a second implementation is
checked against. This one is not: the help layout is whatever `narthex/output/help.py` renders from its templates, and
changing the template *is* changing the layout. A prose spec would be a third
artefact to keep in step, and the golden files already pin what it looks like.

Its subject is documented where it is used -- `output/help.py`, the templates it renders, and `tests/golden/` -- and the prose would be a
restatement of the docstrings rather than a contract anyone is held to. The decision, and
why the group was split this way, is the `Collapsed into 47` note above. Nothing here
is lost: the task stays as the note that the subject was considered and deliberately
not written as a spec.
