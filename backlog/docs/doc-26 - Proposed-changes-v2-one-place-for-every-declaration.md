---
id: doc-26
title: 'Proposed changes, v2: one place for every declaration'
type: other
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# Proposed changes, v2: one place for every declaration

<!-- Moved from the flat tree's `PROPOSALS-v2.md` on 2026-12-10; unchanged at migration, then annotated with current status. -->

## Current status (IR v1)

This is a retained design proposal; its status tables and module inventory are historical
snapshots, not a description of today's package. In particular, §5's `upgrade` and
`upgrade_command` names describe the former serializer API; both helpers have been
removed. The current reader consumes v1 as-is, without migration or normalization, and
rejects former IR versions 2–4 (doc-19 §7). The separate `narthex upgrade` CLI command
remains, but currently reports IR 1 and no codemods. Keep the proposal below as
provenance, not current behavior.

Written 2026-12-05, after the converter became `@converter(<type>)`, and reconciled with the registry/strategy review. The open questions were decided on 2026-12-05; the Decisions section records each one. Nothing here is implemented; `PROPOSALS.md` (v1) is implemented except for what its status section still lists as undecided.

The baseline this is measured against: 370 tests green (3 skipped), pyflakes clean, mypy `--strict` clean on `narthex app tests`, pyright 0 errors, `lint-imports` 2 contracts kept, `narthex check` at myapp 26/37 and narthex 13/20, `narthex ir` byte-identical to `/tmp/tc/ir-rich.json`.

## Status (2026-12-05): implemented

Every section is implemented except §10 and §11, which are deferred by decision. The gates after it: 397 tests green (3 skipped), pyflakes clean, mypy `--strict` clean on 108 files, pyright 0 errors, `lint-imports` 2 contracts kept, `narthex check` myapp 26/37 and narthex 13/20, `narthex ir` identical to `/tmp/tc/ir-rich.json` apart from the line of `get_settings` (337 → 321: the `Setting` class moved out of `core/settings.py`).

| § | What | Where it is now |
|---|---|---|
| 1 | `core/declarations/` | `field.py`, `depends.py`, `base.py`, `command.py`, `command_hook.py` (`CommandHook`), `renderer.py`, `setting.py`, `serialized.py`, `group.py`. `Slot` is in `command.py`, `Options` in `runtime/models.py`. The seven old modules are deleted. |
| 2 | `core/ports.py` | `Application`, `Plan`, `Context`, `Service`. |
| 3 | `core/models.py` | Gone: `core/problems.py` (`Problem`, `Finding`, `LintAt`) and `core/source.py` (`Facts`, `Source`, `relative`). |
| 4 | `core/conversion/` | `__init__.py` (the façade: `convert`, `convert_json`, `validate`, `schema`, `default_json`, `kind_of`, `converter`, `Conversion`, `Converter`), `converter.py`, `builtins.py`. |
| 7 | `core/names.py` | The two stray comments are gone. |
| 8 | The converter owns every form of an annotation | `Converter.schema`, `Converter.default_json`, `Conversion.from_json`, `kind_of`. `reflect.json_schema` is gone; `Settings.from_file`, `from_text` and `_supported` ask the converter. |
| 9 | Codecs | `core/codecs.py`: `Codecs`, `codec`, `@codec`, `@codec.json`, `@codec.toml`. `scalar` and `encode` are thin wrappers; `_toml` asks the registry. |
| 12 | Linter table | `FORBIDDEN_CALLS` in `cli/linter.py`. |
| 10, 11 | Prompt widgets, one class per shell | Not implemented: deferred until their trigger fires. |

What the implementation decided beyond the plan:

- **A third codec form, `@codec.toml(type)`.** The decision named two forms, text and JSON, but `_toml` has to write the types §8 makes valid settings. A `Decimal` is written as a number and a `date` as a quoted ISO string, so that `from_file` reads each back as the kind its conversion takes. Without it a `Decimal` setting could be read but not written.
- **`codec` is exported from `narthex`**, as `converter` is.
- **`_supported` stays in `core/settings.py`**, so the problem of a type that cannot be a setting is raised by `Settings.problems()`, not by `Setting.problems()`: the package does not import the service. The message is the same.
- **`from_file` is strict about kinds.** A scalar must already be of the kind its conversion declares, so `retries = "3"` is still an error; a choice takes its token.
- **`pyproject.toml`** lists `narthex.core.conversion` and `narthex.core.declarations` under `packages`.
- **New tests (27).** `tests/test_codecs.py` (15), `Forms` in `tests/test_convert.py` (5), `AnyConvertedType` in `tests/test_config.py` (7).

Two axes run through this document, and they are kept apart on purpose:

- **What an input is annotated with** (token → value, JSON → value, JSON Schema, tool default, config-file value). One registry: the converter, keyed by annotation (§8).
- **What a value is** (text, JSON record, config-file text). One registry: codecs, keyed by the value's type (§9).

## 1. `core/declarations/`: one module per declaration

Everything an app declares is in `core` already, spread over seven modules. They move into one package, inside `core`, so the layer contract and every import direction stay as they are.

| Module | Holds | Comes from |
|---|---|---|
| `field.py` | `Field`, `FieldInfo`, `UNSET`, `field_info`, `annotated_field` | `core/fields.py` |
| `depends.py` | `Depends` | `core/depends.py` |
| `base.py` | `Shape`, `Declaration`, `Return`, `plain`, `IR_VERSION`, `IR_VERSIONS`, `STREAM_ORIGINS`, and the declaration protocols `Validatable`, `IrSerializable`, `Lintable`, `Registrable`, `Rule` | `core/declare.py`, `core/ports.py` |
| `command.py` | `Command`, `Input`, `Dependency`, `Slot`, `call_arguments` | `core/ir.py`, `Slot` from `core/models.py` |
| `command_hook.py` | `CommandHook` (today `Hook`), `HookKind`, `Outcome`, `is_outcome` | `core/hooks.py` |
| `renderer.py` | `Renderer` | `core/group.py` |
| `setting.py` | `Setting` | `core/settings.py` |
| `group.py` | `CommandGroup`, `Declarations`, `Mount` | `core/group.py` |
| `serialized.py` | `SerializedCommand` | `core/serialize.py` |

Rules:

- `declarations/__init__.py` is empty. Imports name the module: `from ..core.declarations.command import Command`.
- The direction stays acyclic: `field`, `depends` ← `base` ← `command`, `command_hook`, `renderer`, `setting`, `serialized` ← `group`. Nothing in the package imports `tree`, `serialize` or `settings` at run time; those imports are typing-only today and stay that way.
- `Slot` is the one member that is not obvious: it lives in `models.py`, but only `Command` ever uses it.
- `RuleSet` stays in `base.py`. It is the linter's set of rules, but `Shape.lint` names it.
- `plain` stays in `base.py` and is not touched by §9: it is the IR form of a default and a choice, and the IR must not change.
- `Hook` is named `CommandHook` from here on. It keeps its meaning: declared on a group, it runs around every command under it. `Outcome` and `HookKind` keep their names. A hook attached to one command is a new feature and is not in this round.
- `SerializedCommand` moves because it is a command shape, read back from data. Only `cli/linter.py` and `tests/test_declare.py` use it.
- Public names do not change. `CommandGroup`, `Field`, `Depends`, `Outcome`, `Settings` and `App` are still what `from narthex import …` gives; only their module paths change.
- `App` stays in `narthex/app.py`. It imports `runtime`, `output`, `shell` and `agents`, so it sits above the layers by design and cannot move into `core`.

`core` afterwards:

```text
core/
  declarations/
    __init__.py            empty
    field.py  depends.py  base.py
    command.py  command_hook.py  renderer.py  setting.py  serialized.py
    group.py
  ports.py  problems.py  source.py                (§2, §3)
  reflect.py  names.py  errors.py  tree.py  serialize.py
  settings.py  config.py
  convert.py  converter.py  strategies.py  codecs.py   (or conversion/, §4)
```

## 2. `core/ports.py`: two audiences

After §1 it keeps the protocols of the running app: `Application`, `Plan`, `Context`, `Service`. The typing-only imports of `Shape`, `RuleSet`, `Problem`, `Finding` and `LintAt` go with the declaration protocols; `Settings` and `CommandGroup` remain, as annotations of `Application` and `Service`.

## 3. `core/models.py`: three things in one file, and then no file

| Today | Goes to | Why |
|---|---|---|
| `Options` | `runtime/models.py` (with §1) | the root flags of one invocation, beside `PromptSpec`, `ProgressEvent` and `Cursor`; used only by `runtime/argv.py`, `runtime/engine.py`, `runtime/models.py` and `agents/mcp.py` |
| `Problem`, `Finding`, `LintAt` | `core/problems.py` | what is wrong, and where a finding is reported |
| `Facts`, `Source` | `core/source.py` | where a declared function is |

`Slot` has left for `command.py` in §1. With `Options` gone too, nothing called "models" is left: 10 import lines outside `core` and 9 inside it name `core.models`, and each becomes `core.problems`, `core.source` or `runtime.models`.

## 4. `core/conversion/` (with §8, or if conversion grows)

`convert.py` (the façade), `converter.py` (`Converter`, `Conversion`) and `strategies.py` (the eight built-ins, `TRUE`, `FALSE`) are three flat modules for one idea. They could become `core/conversion/{__init__.py, converter.py, builtins.py}`. §8 adds `schema`, `kind_of`, `default_json` and `Conversion.from_json`, so the façade is the place for them: do this with §8. `validate` is a field's own rule, not a conversion; it stays in the façade.

## 5. What stays where

- `core/settings.py`: the `Settings` service (discovery, read, write, merge, the layers, `_supported`, `_toml`, `from_file`, `from_text`). Only `Setting` leaves. §8 changes what four of those functions ask.
- `core/config.py`: the framework's own `config` group, as `shell/commands.py` and `agents/commands.py` are theirs. They are apps, not declaration kinds.
- `core/tree.py`: what declarations resolve to (`build`, `Node`, `dependency_problems`).
- `core/serialize.py`: the IR document around the parts (`tree`, `command`, `walk`, `upgrade`, `upgrade_command`). It loses `SerializedCommand` in §1.
- `core/reflect.py`, `core/names.py`, `core/errors.py`: machinery. `reflect.py` loses `json_schema` in §8.
- `narthex/app.py`: the root, above the layers.

## 6. Imports to update

43 import lines outside `core` and 40 inside it name the modules that move (counted 2026-12-05).

| Importers | Today | After |
|---|---|---|
| `agents/exposure.py`, `agents/mcp.py`, `agents/skill.py`, `output/help.py`, `runtime/argv.py`, `runtime/engine.py`, `runtime/models.py`, `shell/complete.py`, `cli/linter.py` | `..core.ir` | `..core.declarations.command` |
| `__init__.py`, `runtime/engine.py` (`Outcome`); `app.py` (`Hook`) | `..core.hooks` | `..core.declarations.command_hook` |
| `app.py`, `cli/linter.py` | `..core.declare` | `..core.declarations.base` |
| `__init__.py`, `agents/exposure.py`, `agents/mcp.py`, `cli/commands/*`, `runtime/context.py`, `runtime/engine.py`, `runtime/host.py`, `runtime/models.py`, `shell/commands.py` | `..core.fields` | `..core.declarations.field` |
| `__init__.py`, `agents/commands.py`, `cli/commands/*`, `runtime/depends.py`, `runtime/engine.py`, `shell/commands.py` | `..core.depends` | `..core.declarations.depends` |
| `__init__.py`, `agents/commands.py`, `agents/ports.py`, `agents/service.py`, `app.py`, `cli/linter.py`, `shell/commands.py`, `shell/ports.py`, `shell/service.py` | `..core.group` | `..core.declarations.group` |
| `cli/linter.py` (`SerializedCommand`) | `..core.serialize` | `..core.declarations.serialized` |
| 10 lines outside `core`, 9 inside (§3) | `..core.models` | `..core.problems`, `..core.source`, `runtime.models` |

Tests: `tests/test_declare.py` imports `Shape` from `core.declare`, `Hook` and `Outcome` from `core.hooks` and `LintAt` from `core.models`, and uses `serialize.SerializedCommand`; `tests/test_cli.py` imports `Finding` from `core.models`.

## 7. Housekeeping

`core/names.py` ends with two stray copies of the `#: The root flags as help and completion show them…` comment after `GLOBAL_HELP`. Delete them.

## 8. The converter owns every form of an annotation

The type knowledge in `core/strategies.py` is repeated in three more chains. With `@converter(<type>)` that repetition does not become a second method per strategy: it is derived from what a conversion already declares, `json=`.

| What | Where today | After |
|---|---|---|
| JSON Schema of an input | `core/reflect.py:132` `json_schema`; only caller `agents/exposure.py:70` | `Converter.schema(ann)`, exported as `schema(ann)` from `core/convert.py` |
| Value as read from a config file | `core/settings.py:284` `from_file`, `_supported` (`:97`) | asks the converter |
| Value from the environment, `--set` or `config set` | `core/settings.py:319` `from_text` | converts each item of a sequence |
| Default as JSON | `agents/exposure.py:58` `_default` | asks the converter: `default_json(ann, value)`, the default as an argument of the type |

The drift is visible to users: a custom `Date` conversion converts, but its MCP tool argument still has schema `{}` and a `Date` setting is a startup problem.

- **Two sides, one home each.** The conversion says what a value of the type may **arrive** as (`json=`): a token, a JSON argument, the tool schema, the tool default, a config-file value. The codec (§9) says what it **leaves** as: text, a JSON record, config-file text. For every built-in but `Decimal` the two sides are the same.
- **Schema, derived.** `json=` is the JSON Schema type: `boolean`, `integer`, `number`, `string`, and `enum` with the choices. A sequence is `{"type": "array", "items": …}`, a mapping `{"type": "object"}`, and a type no conversion is registered for is `{}`, as today. For the eight built-ins the output is what `json_schema` returns today, `Decimal` included.
- **`reflect.json_schema` goes.** `core/converter.py` imports `core/reflect.py`, so `reflect.py` cannot import the converter; the function moves rather than delegates. `agents/exposure.py` is its only caller.
- **Config files, derived.** `Settings.from_file` keeps its two special cases with their own messages (a choice: `must be one of draft, open, paid`; a sequence: a list, each item through the item's conversion) and replaces the four scalar branches and the final "unsupported type" with the conversion: the raw value must be of the kind the conversion declares, then it is converted. The messages for the built-ins stay, including `setting 'retries' must be int, not str`.
- **Settings types widen.** Every type with a registered conversion becomes a valid setting, so `Decimal`, `Path` and a custom `Date` work. `SUPPORTED` and the startup message for a type with no conversion change; no test pins them. `from_text` converts each part of a comma-separated list, so `list[int]` works where only `list[str]` did.
- **The converter gains four public pieces**: `schema(ann)`, `kind_of(value)` (the JSON kind of a value), `Conversion.from_json(annotation, value)` (the generic JSON-to-value step, raising `ValueError`) and `default_json(ann, value)`.
- **Not this**: a `Strategy` class, or `from_json` / `schema` / `from_file` / `to_file` methods per type, or a `schema=` argument. The decorator is the API.

Files: `core/converter.py`, `core/convert.py`, `core/reflect.py`, `core/settings.py`, `agents/exposure.py`, `tests/test_convert.py`, `tests/test_agents.py`, `tests/test_config.py`.

## 9. One codec registry for value to text and value to JSON

`output/render.py:95` `scalar`, `:116` `as_mapping` and `:134` `inline` are one ordered chain; `output/encode.py:26` `encode` is a second over the same families. A third chain writes a value to a config file, `core/settings.py:85` `_toml`.

- **Shape.** `core/codecs.py`: an ordered registry keyed by the value's type, as the converter is keyed by annotation. Two forms, two decorators: `@codec(Money)` registers the text form, `@codec.json(Money)` the JSON form, and a type may register one without the other. The built-ins are the families the chains already know: `None`, `bool`, `Enum`, `int`, `float`, `Decimal`, `str`, date and time, `PurePath` and `UUID`, `bytes`. Order is part of the contract: `bool` before `int`, `Enum` before `str`. Containers are not codecs; the callers walk them, as they do today.
- **Wrappers.** `scalar`, `inline` and `encode` keep their names and signatures; `_toml` asks the registry. `as_mapping` stays the record recogniser; it answers a different question.
- **`plain` stays.** `core/declare.py:42` `plain` is the IR form of a default and a choice, where a `Decimal` is its `repr`. It is not a codec, and moving it would change `narthex ir`.
- **`Decimal`: the split stays, on purpose.** It arrives as a number or a string (`json="number"` on the conversion) and leaves as a string (the codec). The tool schema and the tool default follow the input side and stay numbers; records and config files follow the output side and are strings. Nothing pinned changes, and the split is now stated in two places instead of three chains.
- **`bytes`: the split stays.** Text decodes it. It has no JSON form, so `encode` refuses it as today; a type that wants base64 registers a codec.
- **`None`.** Text is `null`, JSON is `null`; a codec that has no JSON form simply is not registered with `codec.json`.
- **Why it pays.** Both `PlainOutput` and `RichOutput` go through `scalar`, so one registration covers both, and an app registers its own type once (`Money` as `$1.50` in text, `"1.50"` in JSON).
- **Risk: medium.** `encode` is on the `--json` and MCP path, where exact output is pinned widely. Do it in one step, after §8, with the suite as the gate.

## 10. Prompt widgets (deferred)

`PromptKind` (`runtime/models.py:19`) has six values. `runtime/engine.py:57` chooses one with an if-chain, and four methods of `runtime/host.py` dispatch on it (`_answer` 155, `_members` 203, `_choose` 221, `_show` 240). Progress events are the same shape: `runtime/host.py:293` and `agents/mcp.py:247` each branch four ways on `ProgressKind`.

- **Shape, when it comes.** One small class per kind with `prompt(host, spec)` and `label(spec)`, in a dict keyed by kind; a handler table per host for progress.
- **Trigger.** A third host (v1's later `RichHost`) or a new widget (a date picker, an `$EDITOR` prompt). Until then the cost is one module's if/elif, not duplicated logic.

## 11. One class per shell behind `ShellKind` (deferred)

`shell/complete.py:51` is a strategy in spirit, but `filename` (`:122`), `default_path` (`:132`), `next_steps` (`:148`) and `readme` (`:169`) each branch on the member. Adding a shell is five edits.

- **Shape, when it comes.** `Bash`, `Zsh`, `Fish` and `PowerShell` classes own the template name, filename, default path and next steps; `ShellKind` delegates to them, so the public enum and the goldens in `tests/golden/completion/` stay.
- **Trigger.** A fifth shell (v1's Elvish or Nushell) or `shell completion --static`, whose flag each class would own.

## 12. The linter's forbidden calls as a table

`cli/linter.py:177` `visit_Call` is a chain of `called in (...)` tests. A dict from dotted name to `(rule, message)` is a five-minute tidy. The rules (`RULES`, `:233`) are already strategies with `applies` and `check`. After §1 this file imports `RuleSet` and `Shape` from `..core.declarations.base` and `SerializedCommand` from `..core.declarations.serialized`.

## 13. Already the pattern: leave alone

- **Renderer lookup.** `output/render.py:500` `candidates` with `runtime/engine.py:153` `find_renderer` is a registry keyed by `shape_key`. The tuple tags `("seq", T)` and `("map", K, V)` could become small key classes, but the per-item semantics are subtle and pinned.
- **Failures.** Exit code, kind and text are class attributes (`core/errors.py:104`, `runtime/failures.py:20`).
- **Completion.** `runtime/argv.py:431` `cursor` feeding `shell/complete.py:294` `complete` over four kinds; a handler table is cosmetic.
- **Hooks, slots, generator dependencies.** Two-branch dispatch in `runtime/engine.py:270` and `runtime/depends.py:82`.

## 14. Relation to v1

| v1 item, still undecided | Where it lands in v2 |
|---|---|
| §2 row 3, help text as a template | `output/help.py`; the layout does not change for it |
| §2 row 4, record renderers as templates | Implemented as function-only renderers; a function calls `ctx.render_template(...)` when it wants Jinja2 |
| §1.2 item 7, `shell completion --static` | §11: each shell class owns its template name and a `static` flag |
| §1.2 item 8, Elvish and Nushell | §11 first |
| §3 later, `RichHost` | the trigger for §10 |
| `narthex.testing` fixtures | no proposal |

## Decisions (2026-12-05)

| Question | Decision | What it means |
|---|---|---|
| Shims for the old module paths? | No. Update every import. | `core/ir.py`, `core/hooks.py`, `core/declare.py`, `core/group.py`, `core/fields.py`, `core/depends.py` and `core/models.py` are deleted. The package is 0.1.0, nothing documents the old paths, and each shim would need an `__all__` to pass mypy `--strict`. |
| `CommandHook`: a rename or a new kind? | A rename of `Hook`. | Same meaning, declared on a group, around every command under it. `Outcome` and `HookKind` keep their names. A hook on one command is a new feature, not in this round. Files: `app.py`, `core/group.py`, `core/tree.py`, `tests/test_declare.py`. |
| `SerializedCommand`? | `declarations/serialized.py`. | It is a command shape read back from data; `cli/linter.py` and `tests/test_declare.py` import it from there. |
| `core/models.py`? | Split in this round; the file goes away. | `Options` to `runtime/models.py` with §1; `Problem`, `Finding`, `LintAt` to `core/problems.py`; `Facts`, `Source` to `core/source.py`. |
| Settings types (§8)? | Widen to everything the converter knows. | `Decimal`, `Path` and a custom `Date` become valid settings, `list[int]` works, and the "supported: …" startup message changes. Messages for the built-ins do not. |
| `schema=` on the decorator (§8)? | Not now. | The derived fragment is enough for every type the framework has. Trigger: the first type that needs more than its kind (a `format`, a `pattern`). |
| Codec API (§9)? | Two forms, two decorators. | `@codec(T)` registers text, `@codec.json(T)` registers JSON; a type may register one without the other. |
| `Decimal` in JSON (§9)? | The split stays, on purpose. | It arrives as a number or a string and leaves as a string. Schema, default and arguments follow the input side; records and config files follow the output side. Nothing pinned changes. |
| `bytes` (§9)? | The split stays. | Text decodes it; it has no JSON form and `encode` refuses it as today. |
| Prompt widgets (§10)? | Later. | Trigger: a third host or a new widget. |
| Shells (§11)? | Later. | Trigger: a fifth shell or `shell completion --static`. |

## Acceptance gate

Unchanged from v1, and the same for every step:

- `python -m unittest discover -s tests` green.
- pyflakes clean; mypy `--strict` clean on `narthex app tests`; pyright 0 errors.
- `lint-imports --no-cache`: 2 contracts kept, 0 broken.
- `narthex check`: myapp 26 commands / 37 inputs, narthex 13 / 20.
- `narthex ir` byte-identical to `/tmp/tc/ir-rich.json`. `plain` is what keeps it so.
- Importing `narthex` loads neither `rich`, `jinja2` nor `mcp`.
- `tests/test_layout.py` needs no change: it pins the layer packages, `app.py` and `utils.py`, and the absence of `core/app.py` and `inputs/`. Its private-name rule still applies to the moved code.

Added by §8 and §9:

- `tests/test_agents.py`: the tool schemas of the built-ins are unchanged, `min_total` default `0` and `total` default `2.5` included.
- `tests/test_config.py`: `setting 'retries' must be int, not str` and every other message for the built-ins are unchanged.
- New tests: a custom type's schema follows its `json=`; a `Date` setting loads from a file, from the environment and from `--set`.

## Suggested order

1. §1, with `Slot`, the `CommandHook` rename, `SerializedCommand`, `Options` to `runtime/models.py` and every import updated. A pure move.
2. §2 and §7.
3. §3: `core/problems.py` and `core/source.py`; `core/models.py` is gone.
4. §12. A table; five minutes.
5. §8. The converter owns the schema, the tool default and the config-file form.
6. §9, and §4 with it.
7. §10 and §11 when their trigger fires.

## Not proposed

- Re-export shims for the old module paths.
- A hook attached to one command.
- A `Strategy` class, or per-type `from_json`, `schema`, `from_file` and `to_file` methods.
- Moving `plain` onto the codec registry.
- Moving `App` into `core`.
- A `narthex/builtin/` package for the `config`, `shell` and `agents` groups: it would sit above the layers and import all of them.
- Renaming `tree.py` or `serialize.py`.
