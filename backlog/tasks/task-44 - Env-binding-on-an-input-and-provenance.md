---
id: TASK-44
title: 'Bind an input to an environment variable, and record where each value came from'
status: Done
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - core
milestone: m-2
dependencies:
  - TASK-18
priority: high
type: task
ordinal: 44000
---

# Description

Task-22 was marked In Progress during the 2026-12-03 reconciliation: `Secret` is done,
but the other two thirds of it are not.

# What is missing

1. **Env binding on an input.** `Annotated[Secret[str], Option(env="MYAPP_TOKEN")]` (doc-12
   §3.4) does not parse: there is no `Option(...)` and no `env=` anywhere in the
   declaration path. Today a secret reaches a command as a token or through the
   settings model, never from an environment variable named at the input.
2. **Provenance.** There is no `Origin` / `Source` record. Nothing can answer "which
   source won?" for `--explain-config`, `config explain KEY` or the audit story in
   doc-12. Provenance must be a record with **no value field**, so it cannot leak.

# Acceptance criteria

- [x] #1 An input may name an environment variable, and the variable is read when the token is absent
- [x] #2 precedence is stated and tested: token > environment > default
- [x] #3 An `Origin(name, source, secret)` record exists with no value field, and is reachable from a command
- [x] #4 A canary test asserts the value never appears in stdout, stderr, help or the IR

# Reconciliation

Added during the 2026-12-03 reconciliation, split out of task-22 so env binding and provenance can be scheduled without re-reading the Secret work.

# What was built (2026-12-03)

Design: `backlog/docs/doc-23 - An-input-bound-to-an-environment-variable-and-where-a-value-came-from.md`. Code: `narthex/core/origin.py`,
`Input.env` in `core/declarations/command.py`, the source recording in
`runtime/engine.py::_complete`, and `ctx.origin`/`ctx.origins` in `runtime/context.py`.

- `env=` is a keyword on `Option` and `Argument` (not on `Field`, which is the settings
  model's name; settings variables are derived from the app and field names already).
  It names one variable, and the value is converted by the annotation's own conversion,
  then by the field's `validate` -- exactly as a token is.
- Precedence is the order of `SOURCES` in `core/origin.py`: `token > env > default`, with
  `prompt` for a required input that has none of them. A variable that is set *and not
  empty* counts: `FOO= demo` is how a shell says nothing, so an empty variable falls
  through to the default (doc-18 §6). Set-to-empty and unset are the same choice, and
  `--flag=` is how to ask for `""` on purpose.
- `Origin(name, source, secret)` is frozen and validated in `__post_init__`; it has no
  value field by construction, and a test asserts the field list is exactly those three.
- `ctx.origins` is every input in declaration order; `ctx.origin(name)` one, raising
  `UsageError` naming the inputs the command does actually take.
- Origins are never emitted on their own: a command returns them if it wants them. That
  keeps `--json`, MCP and the dry-run plan record unchanged.

Not done, on purpose: a `--explain` root flag, a list of variables per input, `env=` on
settings fields, and provenance for dependencies. Each is argued in the proposal note.

Two ceilings moved in `pyproject.toml` (CC202 27 -> 29, CC206 25 -> 27) because
`AppContext` gained `origin` and `origins`; the comments there say so.
