---
id: TASK-65
title: Inject the plan, make Plan the context manager, execute steps where declared
status: To Do
assignee: []
created_date: '2026-12-18T00:00:00Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - python
milestone: m-2
dependencies: []
documentation: []
priority: medium
type: feature
ordinal: 65000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Dry-run is command-specific, but its surface hides inside `ctx`: a command takes
`AppContext` only to open `with ctx.dry_run() as plan:` and to read `ctx.dry`, then
defines an inner function with `@plan.step("text {with placeholders}")` and makes a
separate call to it. The redesign converged in review on three changes.

**1. Inject `plan: Plan` by annotation, like `ctx`.** The engine gains a `plan` slot
mirroring the `ctx` slot, with a `__narthex_plan__` marker so `is_plan` never imports
the class (the same trick as `__narthex_context__`). `Plan` joins `narthex.__all__`.
The rule this creates: invocation furniture (`ctx`, `plan`) arrives by annotation;
independent subsystems arrive by `Depends(get_*)`.

**2. `Plan` is the context manager.** `__enter__`/`__exit__` (the `dry_depth`
bookkeeping and the emit on outermost exit) move from `DryRun` into `Plan`; `DryRun`
is deleted. `ctx.dry_run()` stays as an alias — it is part of the core
`ports.Context` protocol — so both spellings work and old code keeps running.

**3. Steps execute where they are declared.** `plan.step(text, fn, *args, **kwargs)`
calls `fn(*args, **kwargs)` in a real run and returns its result; in a dry run it
records `text`, does not call `fn`, and returns `None`. `plan.astep` is awaited the
same way for `async def` bodies. There is no `@plan.step` decorator and no separate
step call: the declaration is the execution moment, so there is nothing for a
`plan()` button to trigger. `{placeholder}` text goes with it — `_fill`, the
unknown-name checks and the sync/async signature validation all disappear — and call
sites format with f-strings (`f"write {plan.root / plan.relative}"`).

What does not change: the `with`-exit emission boundary (`would ...` lines in text,
one `{"dry_run": true, "steps": [...]}` record under `--json`), refusal parity (the
body still runs, so `Conflict` fires in a dry run too), the `ran is None` contract
that tells a body it is a dry run, MCP's `dry_run: true` tool argument, and
`plan.steps` as the data form for readers.

Alternatives considered and rejected, so they are not re-proposed: a detached plan
function (plan/apply split — signature drift, and `--dry-run` would promise steps the
real invocation refuses); a `plan()` batch button (kills mid-step values, forget-hazard
silently runs nothing, two emission endings); auto-steps from whole block code (Python
cannot intercept plain calls from a `with`, the step text must be human, and skipping
arbitrary statements breaks data flow); `plan(text)` as the declarer (breaks the
`step`/`astep`/`steps` word family); an ambient `plan()` reached through hidden
state (a second door to the invocation).

Cost, accepted: a simple one-liner step carries a `lambda:` or a two-line `def` plus
the `plan.step(...)` line; multi-statement bodies keep a plain `def`, undecorated and
uncalled separately.

Migration: the 16 decorator sites — `narthex-tools` `add`/`new`, `settings` (2),
`shell` (3), the `invoices` example (3), `dockerish`, `tests/agents/support.py` — plus
the api-reference dry-run section, the example READMEs, and the `Plan`/`DryRun`
docstrings in `runtime/context.py` and `core/ports.py`.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A `plan: Plan` parameter receives the invocation's plan (the same object `ctx.plan` exposes), and `Plan` is exported from `narthex.__all__`
- [x] #2 `with plan:` opens the plan region; the `DryRun` class is gone; `with ctx.dry_run() as plan:` still works as an alias and the `ports.Context` protocol is intact
- [x] #3 `plan.step(text, fn, *args, **kwargs)` runs `fn` and returns its result in a real run, and records `text` without calling `fn` and returns `None` in a dry run; `plan.astep` does the same awaited
- [x] #4 The `@plan.step` decorator and `{placeholder}` text are gone from the tree (grep-clean); every step text is formatted at its call site
- [x] #5 All 16 call sites are migrated, and the dry-run outputs (`would ...` lines and the JSON record) still match the recorded goldens
- [x] #6 The docs teach only the new form: api-reference dry-run section, example READMEs, and the `Plan`/`Depends`-adjacent docstrings
- [x] #7 The full gate is green: tests, ruff/pyflakes/mypy/rude, import contracts, docs render, vale, rumdl, alint
<!-- AC:END -->

# Reconciliation

Shipped as designed; the three changes landed together in one commit.

**Injection.** `core/reflect.py` gained `is_plan`, the mirror of `is_context`
reading `__narthex_plan__` (the mark sits on both `core/ports.Plan` and the
runtime class, so core never imports either). `SlotKind` gained `"plan"`;
`Command`, `Dependency` and `CommandHook` take an `is_plan` beside their
`is_ctx`, and `CommandGroup` passes both. The engine's slot loop delivers
`inv.plan`, the `Resolver` injects it into dependencies and default factories,
hooks receive it in `call`, `serialize.command` passes it through, and the
completion fake-call builds a `Plan` for a `complete=` callable annotated with
it. `Plan` is in `narthex.__all__`.

**Plan as the context manager.** `DryRun` is gone: `Plan` carries
`__enter__`/`__exit__` (and the async pair) with the dry-depth bookkeeping and
the outermost-exit emit that `DryRun` had. `ctx.dry_run()` returns the
invocation's plan itself, so the alias is the same object — `ctx.plan` already
existed and is now what the docstring points at.

**Declaration is execution.** `plan.step(text, fn, *args)` runs `fn` and
returns its result; in a dry run it appends `text` and returns `None` without
calling `fn`. `plan.astep` awaits. `_fill`, `_placeholders` and the decorator
validation left with `DryRun`; every step text is an f-string at its call site.

**Sites.** All 16 migrated: 12 code sites (`narthex-tools` `add`/`new`,
`settings` 2, `shell` 3, `invoices` 3, `dockerish`, `tests/agents/support.py`)
plus the api-reference section, the tutorial and both example READMEs. In
`add` the scaffold's `plan_command` result became `module` — the name `plan`
now belongs to the injected plan. The tutorial keeps one literal
`ctx.dry_run()` mention because `test_docs` requires the word in the tutorial.

**Docs.** `doc-20` gained the `Plan` row (the frozen-list test reads it);
api-reference gained a `## Plan` section with a runnable example; the
`Plan`/`DryRun` docstrings teach only the new form.

**Tests.** `tests/runtime/test_plan.py` (6): the annotation is `ctx.plan`,
step runs/returns, dry records without calling, `astep` awaited/not awaited,
and the alias opens the same block. Suite counts: narthex **1339 + 2 skip**
(+6 new, and the `__all__` parametrize grew with `Plan`), narthex-tools
179 + 13, examples 47, tools 36.

**Gate (local, all green).** ruff format 252 files; pyflakes; rude 0 errors
(2 pre-existing warnings in untouched task-66 files); mypy 163 files; import
contracts 4/2/1 KEPT; alint 85/85; rumdl; vale 0 errors; `taplo`; `docs_render
--check`; `check_crossgrain_docs` both packages; `narthex check`
`narthex-repo: ok, 6 command(s), 8 input(s)`; `crossgrain validate`
4 projects / 78 tasks; backlog docs 29; workflow run lint 5. Two rude limits
were touched and fixed on the way: the engine's try lost two lines to a
combined `ctx`/`plan` slot branch, and the duplicate `plan` property (mine,
beside the original) came out — AppContext is back at 30 methods.

**Follow-up (2026-12-19):** the alias itself was removed afterwards —
`ctx.dry_run()` and its `ports.Context` entry are gone, `with plan:` is the
only way to open the region, and `ctx.dry` stays as the question it answers.
The tutorial-coverage word in `test_docs` moved from `dry_run` to `--dry-run`
with it, and the python-api pages were regenerated (`Plan` included).
