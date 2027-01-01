---
id: TASK-40
title: Engine flag and differential runs
status: Done
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - python
  - conformance
milestone: m-4
dependencies:
  - TASK-39
priority: low
type: task
ordinal: 40000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Both engines stay runnable during the transition, so that a divergence is caught immediately and the goldens arbitrate.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 NARTHEX_ENGINE=python|rust selects the engine
- [x] #2 Every scenario runs through both engines with identical results
- [x] #3 The pure-Python engine remains in the package as the oracle
- [x] #4 Performance of the fast paths is measured and recorded
<!-- AC:END -->

# Reconciliation

Implemented 2026-12-31. The differential harness (`tools/src/narthex_repo/parity/`)
gained a transition `NARTHEX_ENGINE` selector, a native in-process reference
engine, and a `--profile` fast-path measurement.

The harness moved from one module to a package as part of this task: the selector,
the profile measurement and their tests took `parity.py` past the module-size limit
and the clean-code gate's complexity limit for `main`, so the differential now
lives in `parity/_core.py`, the normalizations in `parity/_normalize.py`, the
fast-path measurement in `parity/_profile.py` and the shared paths and exceptions
in `parity/_common.py`, with `parity/__init__.py` re-exporting what callers
(`crossgrain.toml`'s `from narthex_repo.parity import main`, `test_parity.py`)
already imported. `main` parses the command line in `_arguments`, dispatches to
`_differential_run` or `_profile_run`, and answers the exit code; the flags, the
messages and the exit codes are unchanged.

**Reconciled with TASK-80 and decision-28 (the M-6 native-only stance).** The
selector wording in the original ACs is reconciled, not overridden: the
`NARTHEX_ENGINE` selector lives in the **differential harness tooling**, not on
the public `App`/testing/console paths. TASK-80 pinned those paths as
native-only (`test_public_entries_do_not_fall_back_to_the_python_engine`
replaces `python_engine.drive`/`cli` with stubs that raise and asserts that
`app.invoke` still works), and that regression test still passes untouched --
the selector is nowhere on the public dispatch. The selector selects which
engine the harness's **in-process reference side** drives:
`NARTHEX_ENGINE=python` (default) drives the pure-Python oracle through
`engine.drive`; `NARTHEX_ENGINE=rust` drives the native engine in-process
through `run_native` (the public native path), so the same differential can
validate the native engine against the Rust binary rather than against the
Python oracle. This is the transition mechanism TASK-71 removes (AC #2 there:
"`NARTHEX_ENGINE` and the Python fallback path are removed") once the parity
window closes.

**AC #1.** `select_engine(environ)` reads `NARTHEX_ENGINE`, defaults to
`python`, accepts `python` or `rust`, and raises a clear `ValueError` on any
other value -- never a silent fallback, per the native-only stance. The
`--engine python|rust` flag overrides the environment; both reach the
harness's reference side via `reference(engine)`.

**AC #2.** The differential runs every case in
`crates/narthex-core/tests/fixtures/pipeline/cases.json` (22 cases) through
both engines and byte-compares the six channels (exit code, records, stdout,
stderr, trace, document). `NARTHEX_ENGINE=python` is the oracle-vs-binary
differential; `NARTHEX_ENGINE=rust` is the native-public-vs-binary
differential. `crossgrain run parity-check` runs this in the gate's `check`
group, so AC #2 is confirmed in CI, not assumed.

**AC #3.** The pure-Python engine (`narthex.runtime.engine`) remains in the
package as the differential oracle, unchanged. It is the default reference
side; TASK-71 is what deletes it.

**AC #4.** `parity.profile()` times the suite through three engines -- the
pure-Python oracle (in-process, per-case), the native engine in-process
(per-case, the fast path Python consumers use), and the Rust binary (one
`cargo run`, total) -- records the wall-clock and the native-vs-python,
binary-vs-python, and native-vs-binary speedups to a deterministic
`target/parity/profile.json`, and prints the speedup. The
`parity-profile` crossgrain task runs it in the gate's `check` group and writes
the report. A measurement, not a gate on timing: the leg passes when both
engines ran and the report is written, so a machine's speed never decides the
answer.

Tests: `tools/tests/test_parity.py` gains selector and profile-report tests
(13 new, 29 total). `ruff format`/`ruff check` clean. The selector and profile
run only in the gate's `py` environment (the native extension and `cargo`
are not on this machine); the differential itself is CI-verified.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
