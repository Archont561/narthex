---
id: TASK-43
title: 'Plain (TSV) renderer, and the view that follows the pipe'
status: Done
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - renderers
milestone: m-1
dependencies:
  - TASK-6
priority: high
type: task
ordinal: 43000
---

# Description

Task-15 was marked In Progress during the 2026-12-03 reconciliation because two of
its criteria are not met.

# What is missing

1. **A `plain` renderer**: task-6 specifies "plain output as tab-separated values
   without a header". The `Output` port has `view`, `table`, `tree`, `help` and the
   block methods, but no plain form, and nothing ever writes TSV.
2. **No view switching on a pipe**: criterion #2 asks for "table on a TTY, plain when
   piped". Today the view does not consult `isatty` at all -- the host knows
   (`TerminalHost.color`, `TerminalHost.width`) but the record path does not ask it.

# Acceptance criteria

- [x] #1 `Output.plain(value)` writes tab-separated values with no header
- [x] #2 The default view is `plain` when stdout is not a TTY, and today's view when it is
- [x] #3 `--json` still selects NDJSON, whatever the stream
- [x] #4 A golden pins both the TSV bytes and the TTY/non-TTY switch

# Reconciliation

Added during the 2026-12-03 reconciliation, split out of task-15 so the two unmet criteria have a task of their own instead of hiding in an 'In Progress'.

# Reconciliation

Done, and three things changed on contact:

- **AC1 wanted `Output.plain(value)`.** A method on the output is the wrong
  place: what changes with the stream is *which* text is asked for, not what an
  output can print. It is `narthex/output/tsv.py` -- `records()`, `row()`,
  `field()` -- called by the invocation before it asks `output.view`. An output
  is bound to a terminal and says what that terminal takes; whether a person is
  reading is a fact about the *host*, and the decision belongs there.
- **The one-record case.** A record on its own has no header to name its
  columns, and a bare row of values leaves a caller holding `amount<TAB>state`
  with no idea which is which. A single record is therefore `name<TAB>value` a
  line, the shape `env` has. The first draft wrote the bare row, and the secret
  test caught it: `********<TAB>eu<TAB>s3cret-canary` said nothing about what
  those three fields were.
- **`--json` was not what the help promised.** The help says "one JSON document
  per line", and a handler returning a list wrote the whole list as one
  document. The code is right and the sentence was wrong: a handler that
  *returns* a list returned one value, and only a handler that *yields* produces
  a line each. Both are now pinned, and the help says so.

Added beyond the criteria: `--table`, so a caller that wants the box across a
pipe can ask for it, and `run(..., tty=...)` in `narthex.testing`, because a
`StringIO` is not a terminal and a test that asserts what a person sees needs
one to be.
