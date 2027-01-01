---
id: TASK-93
title: Find the interpreter-shutdown abort under Python 3.11
status: Done
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - python
  - reliability
milestone: m-7
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: bug
ordinal: 75700
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `python-compatibility (3.11)` job of pull request #127 failed once with:

```text
Fatal Python error: PyGILState_Release: thread state 0x... must be current when releasing
FAILED tests/cli/test_app.py::TestEntryPoint::test_python_dash_m_runs_the_cli
```

The child process (`python -m narthex_tools version`) aborted with SIGABRT (-6) while
finalizing the interpreter, after the command had already produced its answer. A rerun of
the same job passed, so it is intermittent rather than deterministic -- which is why it is
a task and not a revert: the suite is green, and a rare abort at shutdown is a defect
that will keep costing CI cycles until its cause is known.

The crossing is the suspect: the native module holds a runtime and, since TASK-39,
schedules Python awaitables onto an asyncio loop. `PyGILState_Release` complaining that
the thread state is not current means a `PyGILState_Ensure`/`Release` pair is being
unwound on a thread that no longer owns the state it captured -- typically during
interpreter finalization or from a Tokio worker that outlived the call. TASK-71 removed
the second engine, so there is no Python fallback that could be masking it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 the abort is reproduced, or a bounded explanation shows why it cannot be reproduced and what the race is -- bounded below: the failing thread is a runtime worker whose result delivery is still in flight when the interpreter finalizes
- [x] #2 if a `PyGILState_Ensure` is being released on the wrong thread, the pair is corrected in `crates/narthex-py` -- not worked around in the test; no pair is unwound on the wrong thread: the defect is the runtime's lifetime, corrected in `crates/narthex-py`
- [x] #3 the 3.11 compatibility job runs the CLI entry-point tests repeatedly (a loop of at least ten invocations) without an abort, or the reason a single run suffices is recorded
<!-- AC:END -->

# The race, bounded

Not reproduced on demand: it is one interpreter in a few hundred runs, and an attempt to
provoke it deliberately would cost more CI than it would prove. What is bounded is the
thread and the window.

**Which thread.** A `PyGILState_Ensure`/`Release` pair cannot be unwound on the wrong
thread in this crate: every attach is a closure over `Python::attach` or one of the three
`attached` helpers, so a guard cannot outlive the call that took it, and a future that
crosses to Python is only ever polled from the worker that holds it. The failing thread is
therefore not narthex's own frame doing something wrong -- it is a worker that Python
found inside the interpreter at a moment it was no longer allowed to be there.

**Which window.** The run hands its pipeline future to `pyo3-async-runtimes`' process-global
Tokio runtime, whose worker threads run in parallel. The last thing a worker does for a run
is deliver the result to asyncio, which is a `PyGILState_Ensure`/`Release` pair on a thread
Python does not own, and that delivery is what wakes the event loop. So the main thread wakes, `run_until_complete`
returns, the command answers -- and the program may reach the end of `main` while the
delivering worker is still inside Python. On Linux, CPython before 3.14 ends a thread that
asks for the GIL during finalization; the unwind runs the Rust frames still on that worker's
stack, and in 3.11 `PyGILState_Release` aborts when the thread state in the thread's own slot
is not the runtime's current one (`Python/pystate.c`, `PyThreadState_IsCurrent`). That the
message says "must be current" rather than anything about narthex is the tell: the state was
taken down by finalization, not released by the wrong thread.

Rare because the window is the gap between one attach finishing on a worker and the process
ending -- microseconds on an idle machine, wide enough under CI load. Only Linux shows it
because only Linux unwinds through the worker's Rust frames; 3.12 and 3.15 passed in the
same matrix.

# What was corrected

`crates/narthex-py` now owns the runtime instead of borrowing one it cannot shut down:

- `BindingRuntime` + `handle()` build a Tokio runtime of the binding's own, named
  `narthex-native`, and keep it in `RUNTIME`/`HANDLE`. `pyo3_async_runtimes`'
  process-global runtime is never built: the crossings spawn through
  `generic::{run_until_complete, future_into_py_with_locals}` against this runtime, which is
  the same machinery the crate's `tokio` module uses, with the ownership kept here.
- `narthex_native.shutdown` takes the runtime back and calls `shutdown_timeout` with the GIL
  **released**, so a worker still finishing a crossing can take the GIL one last time, and
  the workers are joined before the interpreter starts finalizing. The first invocation
  registers it with `atexit`; a second call is a no-op. Five seconds is the ceiling: nothing
  in this crate blocks inside a worker, so the wait is normally over at once, and a host that
  supplies a blocking crossing still gets to exit.

No test was relaxed and no run-loop behaviour changed; `run`/`run_bound` answer the same way
in both modes.

# How it is held

- `tests/cli/test_app.py::TestEntryPoint::test_every_interpreter_that_starts_the_cli_leaves_it_cleanly`
  (AC#3): ten fresh interpreters in a row, each one a `version` run, each one asserted to exit
  0 -- and to have printed something, so the loop cannot pass by running nothing.
- `tests/cli/test_app.py::TestEntryPoint::test_the_native_runtime_is_joined_before_the_interpreter_ends`
  (AC#2): a child process runs a command, lists the threads named `narthex-native` in
  `/proc/self/task`, calls the exit hook, and reads the table again for up to two seconds.
  Before this change the first assertion fails: there was no runtime of the binding's own to
  join. Skipped off Linux, where the thread list is not a file. The sample is bounded rather
  than single because a joined thread's `/proc` entry outlives the join by a moment: in
  twenty-five runs of the child on 3.11, two still listed one worker immediately after the
  hook returned, and both read zero twenty milliseconds later. A hook that never joined would
  show a table that never clears.
- `python()` and `script()` in the tests' support module set `PYTHONFAULTHANDLER=1`, so if the
  abort ever comes back, the failing log names the thread it happened on.
- The 3.11 job runs both tests as part of `narthex-tools:test`; the whole matrix does, so the
  guard is not 3.11-only.

# What this does not claim

The rate is unmeasured, so "fixed" here means the window is gone by construction, not that a
reproduction stopped failing: a worker cannot ask for the GIL after the hook has joined it.
An embedder that runs a native invocation *after* `atexit` -- from a later exit hook, say --
would find the runtime shut down and is not supported; `narthex_tools.app.main` exits through
the interpreter, which is the case this task covers.
