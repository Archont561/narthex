---
id: TASK-48
title: Record the Python-only decision and reconcile the Rust backlog
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T00:00:00Z'
labels:
  - decision
milestone: m-4
dependencies: []
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: high
type: task
ordinal: 48000
---

> **Superseded by decision-28 (2026-12-18).** This task records the 2026-12-10
> Python-only decision and its backlog reconciliation. The Rust tasks were reopened
> and have since been implemented in stages; their current statuses and the remaining
> criteria are tracked in TASK-30 to TASK-42, not by this historical task.

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Decided 2026-12-10: **narthex is Python only.** There is no Rust core, no launcher, no
`narthex build`, and no `crates/`. The evidence that decided it:

- `core/` is 3,849 lines and 17 of its files exist to reflect over typed Python
  (`get_type_hints`, `inspect.signature`, `get_origin`). That is the product, not
  transport, and it does not port.
- Of `runtime/`, only `argv/` (747 lines) is portable; `host.py` and `interaction.py`
  (542 lines) are I/O-bound.
- `cli/` (2,473 lines) is importlib, subprocess and AST: Python-shaped throughout.

The only loss is a ~2 ms launcher fast path. Everything the port was meant to protect —
the IR and `narthex manifest --check` as a cross-implementation contract — survives,
because the IR is Python output either way.

This task is the paperwork that follows from that: the decision is made but the backlog
still describes a plan that will not happen, and a reader cannot tell which is true.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A decision document records the reasoning, the evidence, and what was given up
- [x] #2 Tasks 30-42 and milestone m-4 are marked Dropped with a pointer to the decision, not deleted
- [x] #3 doc-16 ("prototype first, then port") carries a header saying the port half was dropped
- [x] #4 Doc-15 ("lint, check, build, dev") is rescoped: `build` has no Python equivalent
- [x] #5 The backlog state was reconciled against the new statuses (that document has
  since been removed; the per-task statuses and their `## Reconciliation` sections are
  the state now)
<!-- AC:END -->

# Notes

Not a code task. The only file it changes is prose, and the reason it is `high` is that
every other task below references a plan this one settles.

# Reconciliation

All five criteria, checked against the tree on 2026-12-10:

1. `decisions/decision-27 - narthex-is-Python-only-there-is-no-Rust-core.md` — the evidence
   (3,849 lines of reflection, 747 portable, 2,473 of `importlib`/`ast`), what was given up
   (~2 ms of launcher) and two rejected alternatives.
2. TASK-30 to TASK-42 carry `status: Dropped` and a `## Dropped` section naming the
   record; m-3 and m-4 carry the same line in their `## Reconciliation`. Nothing deleted.
3. `doc-16` opens with a header saying the port half was dropped and what survives of it.
4. `doc-15` is retitled and its `build` row is struck; a note above §4 says the section
   describes a launcher that will not exist, and the HTTP half is marked out of scope.
5. A `BACKLOG-STATE.md` summary was rewritten from the files (56 tasks, 32/13/2/9) rather
   than copied. It also recorded what the move found; the one thing it could not settle —
   the stale `packages/narthex-py/backlog/` copy that the sdist grafts — was filed as
   TASK-64. The summary has since been deleted: it restated what each task file already
   says, and drifted from them twice. The per-task statuses are the state.
