---
id: doc-21
title: 'Option, Argument, Field: three names, one input'
type: specification
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# Option, Argument, Field: three names, one input

<!-- Moved from the flat tree's `PROPOSAL-names.md` on 2026-12-10, unchanged. -->

You chose the split: each name is the position it declares, and each refuses the
other. This note is the plan I am executing, and the record of the rule.

## The three names

| Name | Declares | Refuses |
|---|---|---|
| `Argument(default, ...)` | a value typed by position | `prompt=`, `secret=` — a positional is always asked for by name of nothing; it has no flag to hide and no label to show |
| `Option(default, ...)` | a value typed after its `--name` | nothing extra: every field `Field` takes means something for an option |
| `Field(default, ...)` | a field of a **settings model** (a dataclass) | nothing — the model is a dataclass, and this is `dataclasses.field` |

`Annotated[str, Argument(prompt="Month")]` — a positional that must still be
prompted for — is the case `Field` in an annotation covers today. `Argument` in
an annotation keeps `prompt` for exactly that reason; it refuses only `secret`,
which a positional cannot hide anyway because the value is on the command line.

A positional can still be secret -- it is masked in `config` output -- so
**`Argument` refuses none of the keywords.** All three take the same ones. The
difference is *where they may stand*, and that is what each checks.

## Where each may stand

A handler declares its inputs with `Option` or `Argument`; a settings model
declares its fields with `Field`.

- `Option(...)` in a signature position: **fine**, and the parameter must be an
  option (it has a default, or is keyword-only, or is a `bool`). Written for a
  parameter that would be positional, it is refused at declaration:
  *"Option(...) declares --name, but this parameter has no default and is not keyword-only: use Argument"*.
- `Argument(...)` for a parameter that would be an option, likewise refused:
  *"Argument(...) declares a value by position, but this parameter would be --force: use Option"*.
- `Field(...)` in a **handler** signature: still accepted (it is what every
  existing app and this repo already write), but the linter reports it as a
  finding — not an error — saying which of the two to use. A `Field(...)` in a
  settings model is untouched.
- `Option`/`Argument` in a settings model: refused, because a dataclass field
  has no command line to be on.

That last pair is what makes the split real rather than cosmetic: the names are
not aliases, and using one in the other's place is a mistake the framework
names.

## What changes in the repo

Every `Field(` in a handler of `narthex/`'s own CLI becomes `Option(` or
`Argument(` by whether that parameter is an option today. `narthex/settings/commands.py`
and settings models keep `Field(`. `tests/` sources of handlers follow. The
docs string of each name says the rule once.

Every `Field(` in the cli commands are keyword-only → Option. In the shell
commands, `Annotated[ShellKind, Field(convert=...)]` → `Argument(convert=...)`
for the positional one; others → Option.

## Acceptance

- `narthex.__all__` exports `Option`, `Argument`, `Field`. **Done** -- 26 names.
- A handler using `Option` for a positional fails at declaration with the
  message above, and one using `Argument` for an option fails likewise; two
  scenarios pin both.
- `Field` in a handler still works and the linter names it.
- The whole gate stays green, and the repo's own CLI is written with the new
  names.

## What was built (2026-12-03)

- `Option`, `Argument` and `Field` are three functions in `core/declarations/field.py`,
  returning the same `dataclasses.field` and recording which one was written
  (`Declared`, read back by `field_info`). `Input.declared` carries it onward and
  the IR has `"declared"` on every input.
- A misplaced one is a `StartupError` at declaration, with the message above.
  `Option`/`Argument` in a settings model is a `Problem` from `Settings.problems()`.
- `Field` in a handler is the `field-in-handler` lint rule (`narthex check`), naming
  the side to pick.
- The repo's own CLI is migrated: 20 handler inputs across five files now say
  `Option` or `Argument`, and `narthex check` reports none of them. The scaffold
  template writes `Option` too, so a new project starts on the right foot.
- `narthex --help`-visible wording that advised `Field(help=...)` now says
  `Option(help=...) or Argument(help=...)`.
