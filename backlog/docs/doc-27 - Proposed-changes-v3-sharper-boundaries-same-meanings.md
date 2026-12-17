---
id: doc-27
title: 'Proposed changes, v3: sharper boundaries, same meanings'
type: other
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T21:23:14Z'
---

# Proposed changes, v3: sharper boundaries, same meanings

<!-- Moved from the flat tree's `PROPOSALS-v3.md` on 2026-12-10; unchanged at migration, then annotated with current status. -->

## Current status (IR v1)

The status and `Today` sections below are snapshots of the v3 proposal, not a current
source inventory. §10's description of a reader with `upgrade`, `upgrade_command`,
`_upgrade_*` and version 1→2 rules has been superseded: none of those serializer helpers
or migration rules remain. The current reader validates and consumes v1 as-is; former IR
versions 2–4 are rejected without migration (doc-19 §7). The separate `narthex upgrade`
CLI command remains and reports no codemods. The proposed `core/ir/{document,upgrade}.py`
split was withdrawn in §10's status and is not the current structure.

Written 2026-12-03, after the caption row of `Output.table` and the `_captioned` split of
`output/rich.py`. It is measured against the workspace as it stands: 676 tests green,
pyflakes clean, mypy `--strict` clean on 134 files, pyright 0 errors, `lint-imports`
2 contracts kept, `narthex check` ok (13 commands, 20 inputs), `rude` clean, and
`import narthex` loading neither `rich`, `jinja2` nor `mcp`.

Nothing here changes a public name, a documented behaviour, an IR field, a message or a
golden. Each section says what moves, what the new line is drawn on, and what would make
the change visible to a user — that last column must be empty for every step.

**Status (2026-12-03): implemented, except half of §10, which is withdrawn; §4 was
withdrawn and then done on better terms (§14).** The gate after the refactor proper:
676 tests green, pyflakes clean, mypy `--strict --no-incremental` clean on 140 files (was
134: `invocation.py`, `interaction.py`, `transport.py`, `tool.py`, `kinds.py`, `rules.py`
are new), pyright 0/0/0, `lint-imports` 2 contracts kept (`settings` is a new layer inside
`Layers`, not a new contract), `narthex check` ok 13/20, `rude` clean, and `import narthex`
still loads no `rich`, `jinja2` or `mcp`.

**Then M2's gaps were started (§16–§17).** `Secret` (in the framework, at the user's
choice) and `narthex.testing` are done and gated: **740 tests green**, pyflakes clean, mypy
clean on **148 files**, pyright 0/0/0, `lint-imports` 2 contracts kept, `narthex check` ok
13/20, `rude` clean. One ceiling rose: `CC202` 26 → 27, for `AppContext.clock`.

**Before that, a defect review found a bug and one small lost behaviour, both fixed (§14–§15).**
The gate after them: **693 tests green** (17 new), pyflakes clean, mypy clean on **144
files**, pyright 0/0/0, `lint-imports` 2 contracts kept, `narthex check` ok 13/20, `rude`
clean, no heavy import.

| § | Outcome |
|---|---|
| 1 | done — `output/failures.py`; `core/errors.py` docstring follows |
| 2 | done — `runtime/interaction.py`; `TerminalHost` 297 → 180 lines; `CC201` lowered 297 → 258, `CC202` 28 → 26 |
| 3 | done — `runtime/invocation.py`; `engine.py` 404 → 209; `mcp.py` and `complete.py` import from the new home |
| 4 | **withdrawn, then done as §14** — `cursor` needs `_walk`, `_argparse`, `_holding`, `_option`; moving it alone would publish four privates. The `Walker` extraction (§14) made the seam legitimate instead |
| 5 | done — `agents/tool.py`; `exposure.py` 109 → 64 |
| 6 | done — `agents/transport.py`; `mcp.py` 415 → 287; the four shims are public and documented |
| 7 | done — `Blocks` declares its seam (property + `Callable`), `Invocation.output` is required, the engine names no `RichOutput` |
| 8 | done — `core/vocabulary.py`, `tests/core/test_vocabulary.py` |
| 9 | done — `narthex/settings/` (`__init__.py` + `commands.py`), a third layer above `core` |
| 10 | **half** — `core/rules.py` (`Rule`, `RuleSet`) out of `declarations/base.py`; the `core/ir/` split of `serialize.py` is withdrawn (four consumers use it as a namespace for a 174-line module) |
| 11 | done — `cli/handlers/`, `Report`'s record in `cli/renderers.py` as `report_record` |
| 12 | done — `shell/kinds.py` |
| 13 | done — `Service` deleted, the redundant `shape=Report` hint dropped |
| 14 | done — `runtime/argv/` package: `selection.py` (walk, `cursor`, root flags), `parsing.py` (`resolve`, argparse, `probe`), `vocabulary.py` (the shared words); `CC001`'s largest module falls 500 → 469 |
| 15 | done — unknown root options refused by name with a "did you mean"; completion walks past an option it cannot place yet |
| 16 | done — `core/secret.py`: `Secret[T]` redacts in repr/str/format, the text and JSON codecs, the IR and help; `expose()` is the only read; the declaration marks the input secret from the type |
| 17 | done — `narthex/testing/`: `run(app, *argv, ..., width, replace, clock)` and `Result`; the conformance runner *is* `narthex.testing.run`, so the API cannot drift from what its own scenarios use |

The measure used throughout: **a module should be describable by one sentence naming one
kind of thing**, and every import should point *down* the layering the `Layers` contract
already declares (`cli → agents → shell → runtime → output → core`). Where a module needs
the word "and" to be described, or an import points sideways or up, that is a boundary
that has drifted.

---

## 0. Summary

| # | Change | Kind | Risk | Payoff |
|---|---|---|---|---|
| 1 | `runtime/failures.py` → `output/failures.py` | move | none | a writer of text stops living in the runtime |
| 2 | `runtime/interaction.py`: prompts and their formatting leave `host.py` | split | low | host = terminal state; prompts = a question answered |
| 3 | `runtime/invocation.py`: `Invocation` and `Result` leave `engine.py` | split | low | engine = pipeline; invocation = one run's state |
| 4 | `runtime/selection.py`: `cursor` leaves `argv.py`; `Options` leaves `models.py` | split | low | three ideas get three homes |
| 5 | `agents/tool.py`: the MCP tool *surface* leaves `exposure.py` | split | low | exposure = which; tool = what it looks like |
| 6 | `agents/transport.py`: the SDK shims leave `mcp.py` | split | low | server = protocol answers; transport = framing |
| 7 | `output/ports.py` → `Output` and `Terminal` in one file each; `Layout` protocol | split | low | one port one file, and the engine stops naming Rich |
| 8 | `output/blocks.py` finds its console through a protocol, not `_capture` | boundary | low | the mixin stops depending on a private of its subclass |
| 9 | `core/names.py` → `core/vocabulary.py` | rename | none | the IR's `names` and the module called `names` stop colliding |
| 10 | `core/config.py` → `narthex/settings/` (service + `commands.py`) | move | medium | a framework group stops being a declaration kind |
| 11 | `core/serialize.py` → `core/ir/{document,upgrade}.py`; `RuleSet` leaves `declarations/base.py` | split | low | the document and the rules each get a home |
| 12 | `cli/renderers.py` absorbs `Report`; `cli/services/` becomes `cli/handlers/` | rename+tidy | none | `renderers.py` becomes what its docstring already says |
| 13 | `shell/complete.py`: `ShellKind` leaves the completion engine | split | low | a vocabulary stops owning its own algorithms |
| 14 | Delete `core/ports.py: Service` and `cli/renderers.py`'s unreachable path | delete | none | dead vocabulary |

Suggested order: 3, 1, 2, 4 (runtime, one at a time), then 7, 8 (output), 5, 6 (agents),
9, 11, 13, 12, 10 (the two moves that touch packaging), 14 anytime.

---

## 1. `runtime/failures.py` → `output/failures.py`

**Today.** `runtime/failures.py` imports `..output.ports.Output` and writes text through it:
it is the only module in `runtime/` whose whole job is laying out text for a reader.
`runtime` already sits *above* `output` in the contract, so this is legal — but it is the
wrong side of the line the package draws: `runtime` decides, `output` draws.

**Proposed.** Move the file to `output/failures.py`, unchanged except its relative imports
(`from ..core.errors import …` stays, `from .ports import Output` becomes shorter).
`runtime/engine.py` imports `report` from `..output.failures` instead of `.failures`.

**Why it is safe.** `report` is called from exactly two places, both in `engine.py`
(`drive` and `cli`). Nothing in `runtime/` except `engine.py` imports it, and nothing in
`core/` does. `tests/runtime/` does not import it directly; the two failure scenarios in
`features/runtime/` go through `App.invoke`.

**Check.** The rendered failure tree and the `--json` failure body are byte-identical;
`lint-imports` still keeps both contracts.

---

## 2. `runtime/host.py` split: `TerminalHost` and the question it asks

**Today.** `host.py` is 433 lines and `TerminalHost` alone is 297 — the largest class in
the repo, and the one pinned by the `CC201` ceiling. It is two things:

- **the terminal**: `stdout`/`stderr`/`streams`, `interactive`, `cancelled`, `width`,
  `color`, `unicode`, `console`, `configure`, `write`, `progress`, `flush`, `finish` —
  the state and the channels;
- **the question**: `ask`, `_answer`, `_convert`, `_check`, `_members`, `_member`,
  `_choose`, `_show`, `_line`, `_secret_line`, `_prompt_text`, `_matches`, `_show(value)`,
  `_Retry` — how a `PromptSpec` is put to a person and what comes back, including the
  retry loop, the choice-by-number or by-value, the checkbox split and the `Enum` members.

The second group is ~150 lines and imports `core.conversion` only for it. It is a coherent
thing with a name: *a question, answered on a terminal*.

**Proposed.** `runtime/interaction.py`:

```text
class Interaction:            # built with (streams, console) — what a question needs
    def ask(self, spec: PromptSpec) -> Any
    ...
```

`TerminalHost.ask` delegates to `self._interaction.ask(spec)`. The module-level helpers
that only the question needs move with it (`_Retry`, `_YES_NO`, `_show`, `_prompt_text`,
`_matches`). `_width`, `_color`, `_unicode`, `_progress` stay with the host — they are
about a stream, not a question.

**Why it is safe.** `Host` is a protocol; `McpHost` answers `ask` itself and is untouched.
`TerminalHost.ask` keeps its signature and its messages: `"missing {what}"`,
`"{what} is required"`, `"needs yes or no"`, `"is not one of …"` — all pinned by
`features/runtime/prompts.feature`. `CC201`'s ceiling is then lowered from 297 to the new
maximum (expected: `RichOutput` at 258).

**Watch.** `_line`/`_secret_line` read `stdin`; the interaction must hold the same streams
object, not a copy, or the prompt/record interleaving changes.

---

## 3. `runtime/invocation.py`: one run's state leaves the pipeline

**Today.** `engine.py` (404 lines) holds the pipeline (`run_command`, `invoke`, `drive`,
`cli`), the two records of a run (`Invocation`, `Result`), the prompt conversion
(`prompt_spec`, `_complete`), the renderer lookup (`find_renderer`, `_render_item`,
`_call_renderer`), the JSON line (`json_line`) and the help plumbing (`help_text`). The
module needs "and" twice to be described.

**Proposed.** `runtime/invocation.py` holds `Invocation`, `Result`, `new_invocation`,
`json_line` and `prompt_spec` — everything that is *about one run* and nothing that drives
it. `engine.py` keeps `run_command` / `invoke` / `drive` / `cli` / `_complete` / `help_text`.

The renderer lookup (`find_renderer`, `_render_item`, `_call_renderer`) is offered a home
in `output/` as a `Renderers` object over a node chain — **but not in this round**: it is
the one place where `output.shapes.candidates` and `App.renderer_for` meet, and it is
already pinned (v2 §13 says leave it). Leaving `_render_item` on `Invocation` is correct:
it is the invocation that knows which apps it runs under.

**Why it is safe.** `new_invocation`, `Invocation` and `Result` are *used* by
`agents/mcp.py` (`Result`, `run_command`) and by `context.py` (type only); the module they
are imported from is not part of any feature, IR or golden. Moving them changes import
lines only. `pyproject.toml` needs no change (`narthex.runtime` is already listed).

**Watch.** `context.py` imports `Invocation` under `TYPE_CHECKING` from `.engine`; that
line moves too. A stale cycle would show up as an import-linter break, not silently.

---

## 4. `runtime/selection.py`, and `Options` beside its siblings

**Today.** `argv.py` is 467 lines and does two jobs: *resolving* tokens to a node and
*parsing* them against a command (`resolve`, `parse`, `Parser`, `_declare`, `_rewrite`,
`_collect`, `_convert`, `options_in`, `_options`, `options_in`'s aliases) — and
*answering where a half-typed line stands* (`cursor`, `CursorKind`, `is_option`), which is
completion's vocabulary, not parsing's. `cursor` is called from exactly one place:
`shell/complete.py`.

`models.py` mixes `Options` (root flags: what an invocation is given) with `Resolved`,
`Parsed`, `Cursor` (what the walk produced) and `PromptSpec`, `ProgressEvent` (what the
host is asked).

**Proposed.**

- `runtime/selection.py`: `cursor`, `CursorKind`, `is_option`, and `Cursor` moves next to
  them out of `models.py`. `argv.py` keeps `resolve`/`parse` and the argparse machinery.
- `Cursor` may stay in `models.py` if the move draws too fine a line; `cursor` itself
  should move either way — it is the only non-argparse computation in `argv.py`.
- `Options` stays where it is for now: moving it to `invocation.py` would touch nine
  importers for a coin-flip; note it and leave it.

**Why it is safe.** `shell/complete.py` imports `cursor, options_in` from `..runtime.argv`;
`options_in` stays. `Cursor` is imported only by `argv.py` and `complete.py`. The
completion scenarios in `features/shell/completion.feature` pin the behaviour.

---

## 5. `agents/tool.py`: which commands, and what a tool looks like

**Today.** `exposure.py` answers *which commands an agent may call* (`exposed`, `walk`,
`agent_problems`) **and** *what each one looks like to an MCP client* (`tool_name`,
`_schema`, `tool_definition`, `DRY_RUN`). Two audiences: the policy questions (`agents
skill`, `agents mcp`, `App.tree`) and the wire format (only `mcp.py`).

**Proposed.** `agents/tool.py` gets `tool_name`, `_schema`, `tool_definition`, `DRY_RUN`;
`exposure.py` keeps `exposed`, `walk`, `agent_problems`. Both are ~50 lines and one
sentence each.

**Why it is safe.** `tool_definition` is called from `mcp.py` and `skill.py` and pinned by
`features/agents/exposure.feature`; the move changes no JSON. The tool schemas are already
pinned by the MCP feature (`tools/list` payloads).

---

## 6. `agents/transport.py`: the SDK-facing shims

**Today.** `mcp.py` is 415 lines: the server (`McpServer`), the host (`McpHost`, 121
lines), and 100 lines of stream plumbing for the SDK (`_stdio`, `_Owed`, `_Draining`,
`_Answering`, `NOTIFY_SECONDS`, `DRAIN_SECONDS`). The plumbing is about *a request that
was read must be answered* — not about MCP tools at all.

**Proposed.** `agents/transport.py`: `stdio`, `Owed`, `Draining`, `Answering` (made
module-public, since they are now the module's content, not private helpers of `McpServer`).
`mcp.py` keeps `McpServer` and `McpHost`. `serve()` composes them; `_version` stays with
the server (it names the server to a client).

**Why it is safe.** Nothing outside `mcp.py` imports the four names (`tests/agents/live.py`
imports `McpServer` only). The raw-wire drain test in `tests/agents/test_mcp.py` and the
17 typed-client tests exercise the composition end to end.

---

## 7. `output/`: one port per file, and a `Layout` the engine may name

**Today.** `output/ports.py` holds `Terminal` and `Output`. The port file is coherent but
pairs two protocols that are used at different moments (a `Terminal` is what text is laid
out *for*; an `Output` is what lays it out). Separately, `runtime/engine.py` imports
`output.rich.RichOutput` **only** to give `Invocation.output` a default value
(`field(default_factory=RichOutput)`), and `app.py` imports it as the default of `App`:

- the engine never asks Rich for anything — it names the implementation to avoid a `None`;
- `Blocks` (`output/blocks.py`) is a mixin whose methods call `self._capture`, a private
  of a subclass it cannot see, declared in an `if TYPE_CHECKING:` block.

**Proposed.**

1. `output/ports.py` → `output/ports/` with `output.py` (`Output`) and `terminal.py`
   (`Terminal`), re-exported from `output/ports/__init__.py`. Pure move.
2. Add a `Layout` protocol in `output/` — the three properties of a `Terminal` (`width`,
   `color`, `unicode`) — and type `Invocation.output` as `Output`, with the default set
   where the app is: `Invocation.output` becomes a required field, filled by
   `new_invocation` from `root.output`. The engine then imports `output.ports` only.
3. Give `Blocks` a declared seam: `def _capture(self, renderable: RenderableType, *,
   soft_wrap: bool = False, trim: bool = False) -> str: ...` and `_unicode` become a
   **protocol** `Draws` (`output/blocks.py`), which `RichOutput` satisfies structurally.
   The `TYPE_CHECKING` block disappears and the contract is checked by mypy instead of
   trusted.

**Why it is safe.** (2) is invisible: `new_invocation` already receives `root` and already
computes `root.output.for_terminal(host)`. (3) changes no output; pyright/mypy verify the
structural match for `RichOutput` as they verify any protocol.

---

## 8. `core/names.py` → `core/vocabulary.py`

**Today.** The IR has a field called `names` (`cli/load.py` reads `apps_in(names)`), and
there is a module called `names` that is about flag spellings (`kebab`, `flag_name`,
`env_prefix`, `humanize`, `COMPLETE`, `GLOBAL_SWITCHES`). One is a property, the other a
module; the collision costs a reader a beat every time.

**Proposed.** Rename the module to `core/vocabulary.py`. Everything in it is fixed
vocabulary: the reserved words, the spelling rules, the root flags.

**Why it is safe.** Five importers (`engine.py`, `settings.py`, `declarations/*`,
`cli/scaffold.py`, `tree.py`). Nothing public is named after the module path.

---

## 9. `core/config.py` → a package beside its service

**Today.** `core/config.py` is the built-in `config` group; `Settings.group()` imports it
lazily — a deliberate downward import of a *command group* by a *service*. v2 §5 defended
it ("they are apps, not declaration kinds"), but the consequence is that the one thing
`core/` contains that *declares commands* sits among the modules that define the
declaration kinds. The lazy import is a smell that the boundary is drawn wrong:
`settings.py` (220 lines + 50 of helpers) and `config.py` (122) are one feature.

**Proposed.** `narthex/settings/` — `__init__.py` (`Settings`, `get_settings`),
`commands.py` (the `config` group). This puts a service at the top level beside `agents/`
and `shell/`, which is where the three services belong (v2 "Not proposed" rejected a
`builtin/` package *because* it would sit above the layers and import them all; this does
the opposite — each service stays on its own layer).

**Why it costs more than it looks.** `narthex.core.settings` is imported by
`core/ports.py` (type only), `__init__.py`, `app.py`, `runtime/context.py` and
`tests/core/test_settings.py` and `tests/core/test_config.py`; the feature files
(`features/core/config.feature`) do not name module paths. `pyproject.toml` gains
`narthex.settings` in `packages`, and `tests/test_layout.py:148` pins that the list and
the tree agree — so the gate catches a miss. `narthex/core/__init__.py`'s docstring loses
"and the built-in `config` commands". Do this **last**, alone, with nothing else staged.

**Alternative if the move is judged too loud for the gain:** keep it and correct the
docstring in `core/__init__.py`/`narthex/__init__.py` to say plainly that `core/config.py`
is a command group that happens to live with the declarations. Honest either way; the move
is the cleaner line.

---

## 10. `core/serialize.py`, and `RuleSet` off `declarations/base.py`

**Today.** `serialize.py` (174 lines) writes the IR (`tree`, `command`, `walk`,
`unbuildable`) and reads older documents (`upgrade`, `upgrade_command`, `_upgrade_*`).
Both are about the document, so they belong together — but the module is now the only
place where "version 1 → 2" rules live, and they will grow.

`declarations/base.py` (230 lines) holds `Shape`, `Declaration`, `Return`, **and**
`RuleSet` — the latter being lint machinery, imported by `cli/linter.py` and used by
`Shape.lint`. A declaration base naming its own linter's rules is a back-edge to
`cli/`'s concern.

**Proposed.**

1. `core/ir/` with `document.py` (`tree`, `command`, `walk`, `unbuildable`) and
   `upgrade.py` (`version`, `upgrade`, `upgrade_command`). `serialize.py` becomes the
   façade for compatibility, or is removed and its five importers updated.
2. `RuleSet` moves to `core/problems.py` (with `Finding`, `LintAt`) — the rules are about
   what is wrong. `Shape.lint(rules: RuleSet, at: LintAt)` keeps its signature; only the
   import moves.

**Why it is safe.** `walk` is used by `cli/linter.py`; the upgrade path is pinned by the v1
document tests (`{"kind": "renderer", "name": "Task"}` and friends). `RuleSet` is imported
in exactly two places (`declarations/base.py`, `cli/linter.py`).

---

## 11. `cli/`: `renderers.py` becomes true, and `services/` says what it holds

**Today.** `cli/renderers.py`'s docstring says "how the data of the `narthex` commands
prints in a terminal: the report of `narthex check`" — and it imports `Report` from
`cli/models.py` while `Report.as_record()` lives on the model. Two files each hold half of
what `check` prints. `cli/services/` is named for a framework word ("service") that means
something else (a group owner); `tests/test_layout.py:97` pins that every command body is
exactly one call into it.

**Proposed.** Move `Report.as_record()` (and only it — the dataclass's fields stay) into
`renderers.py` beside `render_report`, or move `Report` wholly into `renderers.py`;
rename `cli/services/` to `cli/handlers/` and update `test_layout.py`'s `handler_names`
constant. This is cosmetic but it removes the last place a reader has to learn that
"service" means two different things in one repo.

**Why it is safe.** `Report` is not in any IR or feature. `test_layout.py` is the only
place that names `services`.

---

## 12. `shell/complete.py`: `ShellKind` is a vocabulary, not an engine

**Today.** `complete.py` (336 lines) holds `ShellKind` (126 lines: four members, `names`,
`convert`, `detect`, `script`, `filename`, `default_path`, `next_steps`), `readme`, and
the completion engine (`complete`, `_names`, `_flags`, `_offered`, `_values`,
`_context`, `_clean`, `_root_flags`). `ShellKind` is the one enum in the codebase that
carries algorithms; it is also the natural seam v2 §11 deferred ("one class per shell").

**Proposed.** `shell/kinds.py`: `ShellKind` unchanged (a pure move). `complete.py` keeps
the engine and imports the vocabulary. This is the groundwork v2 §11 needs, without
committing to it.

**Why it is safe.** `ShellKind` is re-exported from `shell/__init__.py` and from
`narthex` (`ShellKind` is public); the re-export makes the move invisible.

---

## 13. Deletions

- `core/ports.py: Service` — a protocol with no implementer and no caller (`grep
  "Service\b"` finds only its own definition; `Settings`, `Agent` and `Shell` each have
  their own `group()` documented in their own port).
- `cli/renderers.py` registers `@app.renderer(Report)` and its body is the only path; the
  `shape=Report` argument in `services/check.py` is therefore redundant — either keep both
  deliberately (document why the shape hint exists) or drop the hint.

---

## What this does not touch

- Every public name re-exported from `narthex/__init__.py` keeps its module of origin's
  *identity* even where the file moves (re-exports protect it), except `Settings`, whose
  move is §9's whole point and is still importable as `from narthex import Settings`.
- The IR, its `ir` key, its upgrade rules and its byte-for-byte goldens.
- `runtime/argv.py`'s argparse usage: **argparse stays** — v1's decision to keep its
  token collection and convert afterwards is sound, and nothing here re-litigates it.
- `output/rich.py`'s drawing: the caption splice is fresh and pinned; no split proposed.
- The BDD layout: `features/` and `tests/` need no new scenarios for any step except the
  ones named above (`test_layout.py`'s constant, `pyproject.toml`'s `packages`).

## Acceptance gate for every step

Identical to v2's, with `rude` added as the standing gate it has become:

- `pytest tests` green (676 today).
- pyflakes clean; mypy `--strict --no-incremental` clean on 134 files; pyright 0/0/0.
- `lint-imports --no-cache`: 2 contracts kept, 0 broken.
- `narthex check`: ok, 13 commands, 20 inputs.
- `rude check narthex tests`: All checks passed — and **the ceilings come down**: after
  §2 `CC201` is `RichOutput`'s 258; after §3 `CC001`/`CC101` are re-measured; no ceiling
  is ever raised.
- `python -c "import narthex"` loads no `rich`, `jinja2`, `mcp`.

## Suggested order (smallest blast radius first)

1. §13 deletions (a diff of two lines).
2. §3 `invocation.py` — one file split, no behaviour.
3. §1 `failures.py` — one file move across one layer line.
4. §2 `interaction.py` — the one split that lowers the largest ceiling.
5. §4 `selection.py`, §5 `tool.py`, §6 `transport.py`.
6. §7 output ports, §12 `shell/kinds.py`, §11 `cli/handlers/`, §8 `vocabulary.py`.
7. §10 `core/ir/`, `RuleSet`.
8. §9 `narthex/settings/` — alone, with the packaging change and nothing else.
