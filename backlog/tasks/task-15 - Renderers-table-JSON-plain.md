---
id: TASK-15
title: 'Renderers: table, JSON, plain'
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - renderers
milestone: m-1
dependencies:
  - TASK-6
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 15000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Commands return data and the renderers present it. Their output is what users and pipes see.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Table, JSON and plain output match the renderers spec and the goldens
- [x] #2 The default is table on a TTY, plain when piped, and --json selects JSON
- [x] #3 No ANSI is written when piped or when NO_COLOR is set
- [x] #4 Scalars, lists, models and mappings each have a defined rendering
<!-- AC:END -->

# Reconciliation

*Reconciled 2026-12-03: all four criteria hold. The earlier note was stale -- it said
"the `plain` (TSV) renderer does not exist and nothing switches view on a TTY versus a
pipe", which stopped being true when task 43 landed and was never corrected here.*

| AC | What holds it | Checked how |
|---|---|---|
| #1 table, JSON, plain match the protocol and the goldens | `RichOutput`, `PlainOutput`, `tsv.py`; `tests/output/test_pipe_golden.py` | the TSV bytes are pinned, escaping included |
| #2 table on a TTY, plain when piped, `--json` selects JSON | `engine._write_result` via `_tty(...)` | `run(app, "rows", tty=True)` -> `id  name...`; `tty=False` -> `id\tname...`; `--json` -> one document |
| #3 no ANSI when piped or under `NO_COLOR` | `runtime/host._color` | no `\x1b` in any of tty / pipe / `NO_COLOR` / `--no-color` |
| #4 scalars, lists, models, mappings each defined | `output/shapes.py` | `42` / `a\nb` / `k: v` (TTY) or `k\tv` (pipe) |

Task 6 (the renderers spec) is collapsed into 47 and says why: the `Output` protocol is
the spec, and it is enforced by a type checker and by the pipe goldens. So "matches the
spec" is "satisfies the protocol, and the pinned bytes do not move".
