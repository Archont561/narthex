---
id: TASK-93
title: Find the interpreter-shutdown abort under Python 3.11
status: To Do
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
- [ ] #1 the abort is reproduced, or a bounded explanation shows why it cannot be reproduced and what the race is
- [ ] #2 if a `PyGILState_Ensure` is being released on the wrong thread, the pair is corrected in `crates/narthex-py` -- not worked around in the test
- [ ] #3 the 3.11 compatibility job runs the CLI entry-point tests repeatedly (a loop of at least ten invocations) without an abort, or the reason a single run suffices is recorded
<!-- AC:END -->
