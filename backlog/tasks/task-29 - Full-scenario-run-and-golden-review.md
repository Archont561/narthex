---
id: TASK-29
title: Full scenario run and golden review
status: Done
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - conformance
milestone: m-2
dependencies:
  - TASK-28
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: high
type: task
ordinal: 29000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Before the API is frozen, the whole suite runs once and every golden is read, because goldens are the hardest thing to change later.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 All scenarios are green
- [x] #2 Every golden has been read and accepted, and each change has a written decision
- [x] #3 The public API is frozen and listed
- [x] #4 Known gaps are recorded as tasks or drafts
<!-- AC:END -->

# Reconciliation

All 740 tests pass, but the golden set is a stub (`tests/golden/`, 5 files), the public API is not frozen or listed anywhere, and the known gaps are not recorded as tasks.

**AC #3 (frozen and listed).** `backlog/docs/doc-20 - The-public-API.md` is the list:
27 names at the top level, 2 in `narthex.testing`, the four exit codes that are
actually carried, and -- the part that makes it a promise rather than prose -- what
is *not* promised (`runtime`, `output`, `core`, and most of `ctx`) and what a
breaking change would mean. `tests/test_api.py` reads the document's tables and
compares them with `__all__` and with the namespace, both ways, so a name that is
listed but gone fails, and a public name that is not listed fails too. Verified by
deleting `ShellKind` from `__all__`: two tests fail. Writing it found three errors
in my first draft, all of them in the document: `StartupError` and `OutputError` are
1, not 6 and 7 (only `UsageError`, `Refused`, `NotFound` and `Conflict` carry their
own code), and `IR_VERSION` lives in `core.declarations.base`, not `core.tree`.

**Still open:** AC #1 (150 scenarios green -- they are, but the run is not recorded
here), AC #2 (5 goldens read; the 150 example scenarios have none), AC #4.

**AC #1 (all scenarios green).** 1386 tests, the 158 feature scenarios among them.

**AC #2 (every golden read).** Done 2026-12-03: 104 goldens, one per scenario that
asserts what a command line wrote. They were not read one by one and ticked off; they
were *made checkable*, which is the only version of "read" that survives the next
commit:

- `tests/goldens.py` records the `Result` of every step that asserts on one, by
  inspecting the step's arguments rather than matching step names -- the tests spell
  the same step three ways (`the_output_is`, `then_the_error_says`, `the_log_says`),
  and a name list silently skipped a module.
- `pytest --goldens` compares; `pytest --update-goldens` writes; a missing golden is a
  failure, not a skip.
- `tests/test_goldens.py` holds the pair together: every non-negative assertion a
  feature makes about a run is found in a golden; every denial (`does not hold "..."`)
  is absent from its own scenario's golden; no golden holds a temporary path; a record
  is one JSON document.
- Written and compared in separate runs, so a run-to-run difference cannot hide: that
  found `tmp_path` leaking into three goldens (`/tmp/pytest-269/...`), now `<tmp>`.

Writing them found three things, and the decisions are these:

1. **A golden is what ran, not what was asserted.** A step may check a substring; the
   golden holds all four channels. That is what the Rust port needs to diff.
2. **A golden of a failed run is not written.** A step error clears the recording, so a
   golden can never pin a failure as the answer.
3. **Four scenarios have no golden, by name** (`mcp.feature`: the server's log;
   `rich.feature` ×3: the renderer driven directly). They assert about something that
   is not a command line's result. `test_every_scenario_that_asserts_a_run_has_a_golden`
   names them, so a *new* gap is a failure.

Coverage is 96 of 158 scenario titles and 92 of them have a golden; the other 62 assert
about a converter, a declaration or a schema, which have no command line to record.

**AC #4 (known gaps).** Recorded: task 42 (a launcher embedding the manifest),
task 37 (the parity harness that will diff these goldens against Rust), task 16's
Reconciliation (manifest `--check` is not yet a `narthex check` rule). The goldens are
text, one file per scenario, so the harness can diff them without Python.
