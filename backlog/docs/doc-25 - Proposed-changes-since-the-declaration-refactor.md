---
id: doc-25
title: 'Proposed changes since the declaration refactor'
type: other
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# Proposed changes since the declaration refactor

<!-- Moved from the flat tree's `PROPOSALS.md` on 2026-12-10; unchanged at migration, then annotated with current status. -->

## Current status (IR v1)

This note preserves a proposal and status snapshot; its dated implementation claims are
historical. The declaration-class baseline below used IR v2 at the time. The current
format is IR v1: former versions 2–4 are rejected without migration or normalization
(doc-19 §7). The built-in skill template now lives at
`narthex/agents/templates/Skill.md.j2`; the former `agents/skill.md.j2` override route
has been removed, and only the current packaged template path is supported.

## Status (2026-12-05)

Implemented and verified (345 tests, pyflakes, mypy `--strict`, pyright and `lint-imports` clean):

- §1.1, §1.2 items 1–6 and §1.3: parser-backed completion, the directive, PowerShell, `Field(complete=...)`, `shell completion` / `shell completions`, the shared helpers.
- §4 and §5: the layout, the import-linter contracts, `ports.py` / `models.py`.
- §2 rows 1, 2 and 5: the completion scripts, the `narthex new` scaffold and the skill document as Jinja2 templates, with `narthex/templates.py` and `App(..., templates=...)`; their output is byte for byte what it was.
- §3: the `Output` port, `PlainOutput` and `RichOutput` in `narthex/output/rich.py`, chosen with `App(..., output=RichOutput())`.

Still undecided at the time of this proposal: §2 row 3 (help text as a template) and §1.2 item 7 (`shell completion --static`). Record renderers were later implemented as function-only declarations; the function may return custom text or call `ctx.render_template(...)` (see doc-19 §5.2).

At that historical baseline, the declaration-class refactor used IR v2: 275 tests green, pyflakes clean, mypy `--strict` and pyright clean, and `narthex check` matching its baselines. That version numbering was superseded by doc-19's IR v1 rebase; former versions 2–4 are now rejected.

## 1. Shell completion

### 1.1 Ask the parser instead of walking the words again

`candidates()` in `narthex/shell/complete.py:204` is a second parser: it keeps `pending`, `skip`, `filled` and `literal`, and has its own `_is_flag` and its own copy of `_NEGATIVE`. The file-name hint and the dynamic values would extend that copy.

| Change | File |
|---|---|
| Split `resolve` into a walk and the raising; completion uses the walk | `runtime/argv.py:44` |
| Split `parse` into collect and convert | `runtime/argv.py:298` |
| Add `Cursor(node, input, prefix, flag)` and `cursor(tree, words)`: the walk for the node, then argparse with a sentinel token in place of the word being typed, read from the input whose `dest` holds it | `runtime/argv.py` |
| Add `is_path` beside `choices_of`, `is_sequence`, `json_schema` | `core/reflect.py` |
| Rewrite `candidates()` on `argv.cursor`; remove `pending`, `skip`, `filled`, `literal`, `_NEGATIVE`, `_is_flag`, `_summary` | `shell/complete.py` |
| Write the directive line | `shell/service.py:33` |
| New tests for `cursor` and the directive; the 275 stay green | `tests/` |

The hint is read off the `Input` the parser named: `input.choices`, `input.complete`, `is_path(input.type)`.

Caveat: on a malformed line the result is the parser's verdict, not today's guess. The existing tests pin today's behaviour, so any difference shows in the suite.

### 1.2 Items from the completion guide

| # | Change | Notes |
|---|---|---|
| 1 | PowerShell as a `ShellKind`: `Register-ArgumentCompleter`, `CompletionResult`, a module on `PSModulePath`; `detect` falls back to `PSModulePath` when `$SHELL` is unset | needs a real `pwsh` to verify |
| 2 | Directive line `:file` / `:none`; scripts act on it (bash `compopt -o default`, zsh `_files`, fish path completion, PowerShell `CompletionCompleters::CompleteFilename`) | an older installed script shows `:file` as a candidate until reinstalled with `--force` |
| 3 | `Field(complete=callable)` for app values; returns values or `(value, description)`; may take the context; a failure yields nothing | optional third output column for zsh grouping |
| 4 | `shell completion cmd\|sh` explains why there is no script; `shell install` refuses them the same way | |
| 5 | `shell completion --directory DIR` writes `<app>.bash`, `_<app>`, `<app>.fish`, `<app>.ps1` and `README.md` | |
| 6 | One scenario matrix generated from `ShellKind`; the bash script calls `command <app> __complete` | |
| 7 | `shell completion <shell> --static` bakes the tree into the script | must be regenerated; no dynamic values |
| 8 | Elvish and Nushell, later | |

### 1.3 Shared helpers

| Helper | Copies today |
|---|---|
| `_NEGATIVE` | `runtime/argv.py:32`, `shell/complete.py:30` |
| `_summary(node)` | `output/help.py:56`, `shell/complete.py:198` (they disagree for a command with no docstring) |
| `_listed(value)` | `core/serialize.py:168`, `cli/linter.py:361` |
| `_text(value)` | `core/serialize.py:235`, `cli/linter.py:366` |
| `isatty` / `_isatty` | `shell/session.py:30`, `runtime/host.py:137` |

- `narthex/utils.py` gets `isatty`, `listed` and `text`. It imports nothing from `narthex`.
- `_summary` becomes `Node.summary` in `core/tree.py`, so help and completion agree.

## 2. Jinja2 templates

Jinja2 remains an optional template dependency. At the time of this proposal, the skill template was `agents/skill.md.j2`; it now lives at `agents/templates/Skill.md.j2` inside the package.

| Target | What the template adds |
|---|---|
| Completion scripts (`shell/complete.py:43-100`) | one file per shell, `{% if static %}`, loops over the tree, a shared macro, an app override |
| `narthex new` scaffold (`cli/scaffold.py:25-160`) | `{{ name }}`, `{{ package }}`, `StrictUndefined`, `{% if %}` / `{% include %}`, a project `templates/` directory |
| Help text (`output/help.py`) | sections as `{% if %}`, a `row()` macro, `metavar` / `pad` filters, an app-supplied `help.j2` |
| Record renderers (`core/group.py:52`) | `@app.renderer(Task)` registers a function that returns text or calls `ctx.render_template(...)` |
| Skill document | an override directory, `{% extends %}` |

Not templated: `output/render.py`, JSON and IR, error messages, `config init` values.

Trap, checked: the bash script has three `${#words[@]}` and zsh has `${#completions}`, and `{#` opens a Jinja comment, so rendering today's scripts as templates fails with `TemplateSyntaxError: Missing end of comment tag`. Fish is clean. Those spots need `{% raw %}` or another spelling. The scaffold strings contain no Jinja tokens.

Shared infrastructure:

- `narthex/templates.py`: `environment()` with `autoescape=False`, `trim_blocks`, `lstrip_blocks`, `keep_trailing_newline`, `StrictUndefined`, and a `ChoiceLoader` (app override directories first, then the package). Filters: `pad`, `backtick`, `metavar`, `shquote`.
- Lazy import, as `Agent.skill()` does in `agents/service.py`.
- A `[tool.setuptools.package-data]` entry for each template directory (`"narthex.agents" = ["*.j2"]` exists today).
- Golden tests against today's output, and one test that an override wins.
- `App(..., templates=Path("templates"))`.

## 3. Rich as the output renderer

The boundary stays: renderers return `str`, and `--json` and MCP skip them.

- `Output` protocol (`view`, `table`, `tree`, `style`); the current code becomes `PlainOutput`; `RichOutput` lives in `narthex/output/rich.py`; `App(..., output=RichOutput())`. The engine and `ctx.table` / `ctx.tree` / `ctx.style` call the port, so `app/cli/renderers.py` is unchanged.
- Rich settings: `markup=False`, `emoji=False`, `highlight=False`, `width=host.width`, `no_color=not host.color`, `box.ASCII` when `host.unicode` is false.
- One `Console` per invocation, kept on the `Invocation`.
- Lazy import; `rich>=13` as an optional dependency (`narthex[rich]`).
- Tests: golden text at width 80 with colour off, one with colour on, one where `[bold]` in data prints literally.
- Later: renderers may return Rich renderables (detect with `hasattr(value, "__rich_console__")`, widen `check_text` in `core/errors.py:142`); a `RichHost` behind `Host` (`runtime/host.py:59`) for prompts, progress and console lines.
- Not now: deleting `output/render.py`. Failure reports and tests depend on its exact output.

Rich is installed for the system Python, not in the `/tmp/tc` venv.

## 4. Package layout and import-linter

Target layers, higher may import lower:

```text
narthex.cli
narthex.agents      narthex.shell        (independent of each other)
narthex.runtime
narthex.output
narthex.core
```

`narthex/__init__.py` and a new `narthex/app.py` sit above; modules outside the list are not checked.

```ini
[importlinter]
root_package = narthex
exclude_type_checking_imports = True

[importlinter:contract:layers]
name = Layers
type = layers
layers =
    narthex.cli
    narthex.agents
    narthex.shell
    narthex.runtime
    narthex.output
    narthex.core

[importlinter:contract:features-are-independent]
name = shell and agents do not import each other
type = independence
modules =
    narthex.shell
    narthex.agents
```

Run on the current tree (import-linter 2.17): 52 files, 218 dependencies. Independence is kept. Layers is broken by 21 imports, all from `narthex.core`:

| From `narthex.core` | Imports | Where |
|---|---|---|
| `narthex.runtime` | 11 | `app` ×3, `ir` ×2, `config` ×2, `settings`, `serialize`, `group`, `hooks` |
| `narthex.inputs` | 6 | `ir`, `settings` ×2, `group`, `declare`, `config` |
| `narthex.output` | 2 | `errors` (Tree), `group` (`shape_key`) |
| `narthex.agents` | 1 | `app` |
| `narthex.shell` | 1 | `app` |

Moves:

1. `core/app.py` → `narthex/app.py`; `core/tree.py` and `core/serialize.py` take a `CommandGroup` instead of an `App`.
2. `Depends` → `core/depends.py`.
3. `inputs/` dissolves: `core/fields.py` (`Field`, `field_info`, `FieldInfo`, `UNSET`) and `core/convert.py` (`convert`, `convert_json`, `validate`). `from narthex import Field` is unchanged.
4. `is_context` → `core/reflect.py` as a marker check (`AppContext.__narthex_context__ = True`); core annotates with a `Context` protocol from `core/ports.py`.
5. `shape_key` → `core/reflect.py`.
6. The failure layout (`_failure_nodes`, `_text_lines`, `report`) → `runtime/failures.py`; `core/errors.py` keeps the exception types, `exit_code_of` and `failure_body`.
7. `GLOBAL_HELP` → `core/names.py`; `Node.summary` → `core/tree.py`.

Then `import-linter` in the dev extras and `lint-imports` beside mypy and pyright. import-linter sees modules, not names, so a "no private imports across modules" rule needs a small AST test of its own.

## 5. `ports.py` and `models.py`

`ports.py` per package; protocols import nothing at runtime, so they cannot create a cycle.

| Module | Contents |
|---|---|
| `core/ports.py` | `Validatable`, `IrSerializable`, `Lintable`, `Registrable`, `Rule` (from `core/declare.py`); new `Context`, `Service` |
| `output/ports.py` | new `Output` |
| `runtime/ports.py` | `Host` (from `runtime/host.py:59`) |
| `shell/ports.py`, `agents/ports.py`, `cli/ports.py` | `Shell`, `Agent`, `Toolchain`, `Scaffold` as protocols |

`models.py` for records without behaviour.

| Module | Contents |
|---|---|
| `core/models.py` | `Problem`, `Finding`, `Facts`, `Source`, `LintAt` (from `core/declare.py`); `Slot`, `Options` (from `core/ir.py`) |
| `runtime/models.py` | `Resolved`, `Parsed` (from `runtime/argv.py`) |
| `cli/models.py` | `Report` (`cli/linter.py`), `NewTool` (`cli/scaffold.py`) |

The declarations stay where they are (`Command`, `Input`, `Dependency`; `Hook`, `Outcome`; `CommandGroup`, `Renderer`, `Mount`; `Node`; `Setting`, `Settings`): each answers for itself (`problems`, `to_ir`, `lint`, `register`). `core/declare.py` keeps `Shape`, `Declaration`, `Return`, `RuleSet` and the IR version constants.

## Open decisions

- Completion: file names only for path-like inputs (recommended) or whenever nothing else is offered; PowerShell as a module on `PSModulePath` (recommended) or a `.ps1` plus a profile line; whether static scripts are worth building; whether `pwsh` can be run somewhere.
- Order: layout and contracts first (recommended), or Rich first.
- Unanswered since before the completion guide: `narthex.testing` harnesses as pytest fixture factories (`app_harness(app)`). Four clarifying questions were sent and skipped, and pytest is not installed in `/tmp/tc`. There is no proposal for this yet.
- Help text as a template remains open (§2, row 3). Record renderer functions, with templates invoked through the context, are implemented.

## Verification limits

- Only bash is installed in the sandbox. zsh and fish can be reinstalled to test the completion scripts; PowerShell, Elvish and Nushell cannot be run here.
- The import-linter numbers are from a run on the current tree. The moves have not been made, so the contracts passing afterwards is expected, not measured.

## Suggested order

1. Layout moves and import-linter contracts (§4). Pure refactor; the 275 tests must stay green.
2. `ports.py` / `models.py` (§5) and `narthex/utils.py` (§1.3).
3. Parser-backed completion and the guide items (§1.1, §1.2).
4. Completion scripts and scaffold as templates (§2, rows 1 and 2).
5. `Output` port and `RichOutput` (§3).
6. Help text as a template (§2, row 3), once decided; record renderer functions are implemented.
