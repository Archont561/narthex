---
id: TASK-71
title: Delete the superseded Python engine after parity
status: Done
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - python
  - rust
  - migration
milestone: m-4
dependencies:
  - TASK-37
  - TASK-40
documentation:
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: migration
ordinal: 71000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The parity window ends with deletion, not coexistence (doc-31, section 1).
Once TASK-37's differential runs are byte-green across the suite with the Rust
engine and TASK-40's flag has carried both engines through a full cycle, the
Python counterparts of the proven stages are removed: `runtime/argv/`, the
invocation loop in `runtime/engine.py`, the graph structure in
`runtime/depends.py`, and help plus the simple renderers. What stays Python is
what decision-28 assigns it -- the reflector, I/O, the Rich-layout renderers
and the service bodies. The engine flag and its fallback go with the deletions:
two engines never become the way it is.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 every stage proven byte-exact has its Python counterpart deleted -- argv parsing, the invocation pipeline, the DI graph structure, help and TSV/plain renderers -- and the suite stays green after each deletion
- [x] #2 `NARTHEX_ENGINE` and the Python fallback path are removed; one engine runs the suite
- [x] #3 decision-27's reflector files and the services (settings, shell, templating, agents) remain Python -- deletion stops at the seam named in doc-31 section 2
- [x] #4 the final differential report (both engines, byte-identical, full suite) is recorded as the evidence the deletions were safe

M-6 decision (2026-12-17): the native-only decision confirms that no
missing-extension Python fallback may be introduced.
<!-- AC:END -->

# Implementation notes

## Deleted

| Path | Lines | Its Rust counterpart, already byte-green |
| --- | --- | --- |
| `packages/narthex/src/narthex/runtime/argv/` (`parser`, `parsing`, `selection`, `tokens`, `vocabulary`) | 827 | `crates/narthex-core/src/argv/`, `crates/narthex-core/tests/argv.rs` |
| `packages/narthex/src/narthex/runtime/engine.py` | 325 | `crates/narthex-core/src/pipeline/`, `crates/narthex-core/tests/pipeline.rs` |
| `packages/narthex/src/narthex/runtime/depends.py` | 109 | the pipeline's provider graph (`crates/narthex-core/tests/pipeline.rs`) |

1261 lines, none replaced. With them went the tests that drove them directly --
`tests/runtime/test_selection.py` (the Python walk), the oracle half of
`tests/test_native.py`, and the argv fixture generator
(`crates/narthex-core/tests/fixtures/argv_fixtures.py` +
`tools/tests/test_argv_fixtures.py`). The frozen bytes under
`crates/narthex-core/tests/fixtures/argv/` stay: they are what the Rust stage is
held to now, and `tests/argv.rs` says so.

They could not land as three separate green commits: the three modules are one
import graph (`engine` imports `argv` and `depends`), so a partial deletion does
not import at all. Each module's proof is separate and predates the deletion --
the stage runners in the table above, and the differential report recorded under
AC#4 -- and the whole suite is green after the deletion, which is the property the
criterion is after.

## Deliberately kept: the output port (AC#1, reconciled)

AC#1 names "help and TSV/plain renderers". They are not a second renderer and they
are not deleted -- `native.HostAdapter._help` renders help through
`output/help.py` (a Jinja template an app may override), `invocation.records`
serializes through `output/tsv.py`, and `app.PlainOutput` is
`output/plain.py`. They are the Python half of the output seam that the Rust stage
calls, so deleting them would delete the extension point rather than a duplicate.
The reasoning and the table are in doc-31 section 2.1; the criterion's other items
-- argv, the pipeline, the DI graph -- are gone.

## The evidence the deletions were safe (AC#4)

The last gate that ran with **both** engines present is
<https://github.com/Archont561/narthex/actions/runs/53182579315>, the run for the
commit titled *Publish the differential report from the gate* (green: gate,
goldens, docs and all five `python-compatibility` jobs). It published the report
as the `parity-report` artifact (id `18417974594`, 4326 bytes,
`target/parity/report.json` and `target/parity/profile.json`, retained to
2027-01-31). At that commit `parity.reference()` was still the pure-Python
engine -- `NARTHEX_ENGINE` defaulted to `python` -- so the `parity-check` leg
inside `crossgrain run check` diffed the Python engine against the Rust binary
over every case of the pipeline suite, on all six channels, and passed
byte-identical; `parity-profile` measured all three sides in the same run.

The deletions are the commit after it, and their own gate is
<https://github.com/Archont561/narthex/actions/runs/53184123925> -- green on
gate, goldens, docs and all five `python-compatibility` jobs, with one engine
left in the tree.

The history is ordered for exactly this reason: the artifact upload went in
*before* the fixture generator moved to the native driver, so a report with both
engines in it exists at all. Rebuilding that report is no longer possible -- that
is the point of the task, and why the artifact is cited rather than regenerated.

## `NARTHEX_ENGINE` and the fallback (AC#2)

`tools/src/narthex_repo/parity/{__init__,_core,_profile}.py` lost `ENGINES`,
`ENGINE_FLAG`, `select_engine`, `_python_reference` and the `--engine` flag;
`reference()` now always drives the binding in-process, and `--profile` measures
two sides instead of three. `tools/tests/test_parity.py` asserts the selector's
absence rather than its behaviour: there is no module left to select, and
`importlib.util.find_spec` in `tests/test_native_entries.py` proves the three
deleted modules cannot be imported.

## Merged

Rebase-merged as `6095f86` (pull request #123) after a green gate on every commit
in the stack -- `validate / gate`, `goldens`, `docs` and all five
`python-compatibility` jobs.

## Where the seam stayed (AC#3)

`core/reflect.py` and the declaration reflectors, `core/codecs.py`, `runtime/host.py`,
`runtime/interaction.py`, `output/rich.py`, `output/blocks.py` and all four services
(`settings/`, `shell/`, `templating/`, `agents/`) are untouched by this task -- the
diff touches no file under those directories except the docstrings in
`runtime/__init__.py`, `runtime/invocation.py`, `runtime/native.py` and
`shell/complete.py` that described the deleted engine, and the import contracts in
`packages/narthex/pyproject.toml`, which lost the `argv` layer and the
`engine | native` alternation because one of those names no longer exists.
