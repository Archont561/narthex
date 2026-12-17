---
id: TASK-27
title: 'Documentation: tutorial and API reference'
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - docs
milestone: m-2
dependencies:
  - TASK-25
  - TASK-26
priority: medium
type: docs
ordinal: 27000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A library is only usable if someone can learn it in ten minutes and look up the details.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A ten-minute tutorial builds a small CLI from an empty directory
- [x] #2 The API reference covers App, command, Option, Argument, Depends, Secret, Context, the error base class and narthex.testing
- [x] #3 Every public name has at least one example
- [x] #4 The docs use narthex naming throughout
<!-- AC:END -->

# Reconciliation

No tutorial and no API reference. The docstrings are the only documentation.

**Built.** `docs/tutorial.md` (about ten minutes: scaffold, two commands over a file,
the error codes, a dry run, `Depends`, a renderer, a secret, a test) and
`docs/api-reference.md` (every name in `doc-20`, each with an example). Every command
and every output in both was run to write it -- which caught four wrong claims:
`Secret` has `.expose()` and no `get_secret_value()`; `validate=` refuses by raising
`ValueError`, not by returning a message; `codec` registers with `@codec(Type)`, not
`codec.register(Type, text=...)`; and `list-tasks` returns its list as **one** record,
so `.record` is the list and `.records` is `[[...]]`. It also caught that the
tutorial's own `cli.py` had dropped `main()`, which the scaffold's `__init__.py`
imports -- a reader following along would have been broken on step 3.

`tests/test_docs.py` keeps it honest: every one of the 27 names must be discussed and
used in a Python example, every relative link must resolve, and the tutorial must
still say how long it takes and start from `narthex new`. Writing that test is what
found the missing `Depends` and `Secret` sections.

AC #4 (narthex naming) has nothing to rename: the name has been `narthex` since the
first commit, `c2fce29`. The test checks the three documents for the placeholder names
a draft might have left behind, and there are none.
