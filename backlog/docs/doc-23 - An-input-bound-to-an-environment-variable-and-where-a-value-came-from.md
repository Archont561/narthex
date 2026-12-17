---
id: doc-23
title: 'An input bound to an environment variable, and where a value came from'
type: specification
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# An input bound to an environment variable, and where a value came from

<!-- Moved from the flat tree's `PROPOSAL-env-and-origin.md` on 2026-12-10, unchanged. -->

The two halves that are missing, designed together because they are one idea:
a value has a **source**, and an input may name one of its sources.

## 1. `env=` on a handler input

```python
@app.cmd
def deploy(token: Annotated[Secret[str], Option(env="MYAPP_TOKEN")]) -> None: ...
```

`env=` is a keyword on `Option` and `Argument` — not on `Field`, which is the
settings model's name and whose variables are already derived from the app name
and the field name. A model that names its own variable would be a second
convention in the same file.

It names **one** variable. Not a list: a list invites "what if the first is
empty", and empty is a value.

### Precedence — stated once, in `Input`

A value is taken from the first of these that is present:

1. **token** — the flag on the command line, or a positional.
2. **env** — the variable named by `env=`, when it is *set* (present in the
   environment, even if empty).
3. **default** — `default=` / `default_factory=`.
4. **prompt** — only when the input is required and nothing above produced a
   value.

A prompt can only ever serve a **required** input, and a required input has no
default, so in practice the case that matters is: required + `env=` → the
variable or the prompt. That is the one that needs a test.

## 2. `Origin`: where each value came from

```python
Origin(name: str, source: Literal["token", "env", "default", "prompt"], secret: bool)
```

- **No value field.** It is the whole reason the record exists — a record you
  can hand to `--explain` or log without checking whether it leaks.
- `name` is the input's name, not the variable: the variable name is in the IR
  already and may itself be sensitive in a contrived setup.
- `secret` is `True` when the input is a `Secret`, so a consumer knows not to
  go looking for a value even though there is none.

### How a command reaches it

`ctx.origin(name)` — one input by name, a `UsageError` for a name the command
does not have. Plus `ctx.origins`, every input of this command, in declaration
order. That is the audit story: `for origin in ctx.origins: ...` next to the
work it describes.

The source is recorded while the values are completed (`engine._complete`),
before hooks and long before the handler, so an `Origin` is available in a
`before` hook as well.

### Under `--json` and over MCP

Origins are **not** records and are never emitted on their own. They reach the
output only if the handler returns them — which is what makes `--explain` a
thing an app writes, not a thing the framework prints behind its back. The one
exception is the existing `{"dry_run": true, "steps": [...]}` record, which is
unchanged.

## Acceptance criteria, restated as tests

| AC | What pins it |
|---|---|
| #1 an input names a variable, read when the token is absent | a scenario: `--json deploy` with `MYAPP_TOKEN` set, then with the token given instead |
| #2 token > env > default | three runs of one command with all three present, then two, then one |
| #3 `Origin` with no value field, reachable from a command | `ctx.origin` / `ctx.origins`; a test asserts `dataclasses.fields(Origin)` has no `value` |
| #4 the value never appears in stdout, stderr, help or the IR | a canary value in the variable, asserted absent from all four |

## What this deliberately does not do

- **`--explain` as a root flag.** That is a framework-wide behaviour (print
  origins for every input of the command instead of running it) and it needs a
  decision about whether it composes with `--json`, `--dry-run` and MCP. The
  record makes it possible; shipping the flag half-considered would be worse
  than not shipping it. The settings layer's `config list` already shows its
  own sources, unchanged.
- **A list of variables, or `env=` on settings fields.** See above.
- **Provenance for dependencies.** A dependency provides a value, not an input;
  nothing in the task asks for it and there is no natural "source" to name.
