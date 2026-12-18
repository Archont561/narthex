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
- [ ] #1 A `plan: Plan` parameter receives the invocation's plan (the same object `ctx.plan` exposes), and `Plan` is exported from `narthex.__all__`
- [ ] #2 `with plan:` opens the plan region; the `DryRun` class is gone; `with ctx.dry_run() as plan:` still works as an alias and the `ports.Context` protocol is intact
- [ ] #3 `plan.step(text, fn, *args, **kwargs)` runs `fn` and returns its result in a real run, and records `text` without calling `fn` and returns `None` in a dry run; `plan.astep` does the same awaited
- [ ] #4 The `@plan.step` decorator and `{placeholder}` text are gone from the tree (grep-clean); every step text is formatted at its call site
- [ ] #5 All 16 call sites are migrated, and the dry-run outputs (`would ...` lines and the JSON record) still match the recorded goldens
- [ ] #6 The docs teach only the new form: api-reference dry-run section, example READMEs, and the `Plan`/`Depends`-adjacent docstrings
- [ ] #7 The full gate is green: tests, ruff/pyflakes/mypy/rude, import contracts, docs render, vale, rumdl, alint
<!-- AC:END -->

# Reconciliation

Independent of TASK-66; either may land first. Both were designed in review on
2026-12-18 (Depends ergonomics thread) and neither has started.
