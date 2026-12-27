---
id: TASK-72
title: Port app-declared renderers, templates and the plan to the Rust facade
status: Done
assignee: []
created_date: '2026-12-27T00:00:00Z'
updated_date: '2026-12-29T00:00:00Z'
labels:
  - rust
  - authoring
milestone: m-3
dependencies:
  - TASK-35
  - TASK-36
  - TASK-38
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: task
ordinal: 72000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-38's worked example (`examples/invoice-rs`) is the dogfood that answered
what a Rust author can and cannot say today. Three things the Python twin says
have no Rust spelling, and the differential harness had to declare each one
instead of comparing it:

- **an app-declared renderer.** `@app.renderer(Invoice)` has no counterpart:
  `ir::model::Renderer` exists and `host::FunctionKind::Renderer` names the
  crossing, but `pipeline::emit` never consults `document.renderers`, so every
  record takes the framework's own view.
- **a plan.** There is no `Plan` and no `plan.step`, and `--dry-run` sets
  `Cx::dry_run` that no body can read (`Native::call` drops the context), so a
  dry run of a writing command would write.
- **a template.** `ctx.render_template("summary.txt.j2", ...)` is Jinja and
  stays Python (doc-31 section 2), but its *registration* as a renderer is what
  Rust needs, and the renderer port above carries it.

The harness is the instrument: `conformance/invoices/known-differences.json`
lists these surfaces today, and each entry fails the run once its difference
stops existing — so closing them is a change the gate asks for, not one it
tolerates.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 the pipeline asks the host for a registered renderer before it renders a record, per item for a list whose item type is the rendered one, nearest app first -- the semantics `runtime/invocation.py` implements
- [x] #2 the facade offers the registration the builder is missing, and the IR it assembles carries the renderer rather than `Vec::new()`
- [x] #3 a body can read the run's context, `dry_run` among it, so a Rust command declares its writes the way `plan: Plan` does in Python
- [x] #4 the surfaces `conformance/invoices/known-differences.json` lists for the example stop differing, and their entries are deleted
<!-- AC:END -->

# Notes

## All four criteria are met

- **#1, the dispatch.** `narthex-core/src/pipeline/renderers.rs` is the
  reference's `find_renderer` over the IR's *declared* types, because a
  `serde_json::Value` carries no type of its own: a command says what it returns
  (`Invoice | None`, `list[Invoice]`), those words are the keys a renderer
  registers under, and the walk is the reference's order -- the container's key
  before the item type, the nearest app in the chain before the ones further
  out. `pipeline::emit` now asks before it draws, renders one line per item for
  a list whose item type is registered, and crosses `Host::call` with
  `FunctionKind::Renderer`.
- **#2, the registration.** `App::builder(...).renderer(name, module, qualname,
  body)` is the builder's missing verb; the body is filed under
  `module:qualname` like every other one, and the IR carries the `Renderer`
  rather than `Vec::new()`.
- **#4, the harness.** The eight entries the differential run needed are
  deleted, and the run itself is what proves they were not needed: the seven
  that remain all belong to TASK-74 (the framework's own table and error tree),
  and the worked example's `README` and module docs say so.
- **#3, the plan.** `host::Plan` is the reference's `Plan`: `step(text, body)`
  runs the write in a real run and records the text in a dry run, `dry_run()`
  is `ctx.dry`, and `Cx` carries one plan per invocation, so every crossing
  sees the same steps. The pipeline writes them once the handler has ended --
  `would ...` lines for a person, one `{"dry_run": true, "steps": [...]}`
  record under `--json`, and the record in the run's own records either way,
  which is what an after hook reads. The facade offers `handler_plan`,
  `before_plan` and `after_plan`: the invocation's plan is the first argument
  of a body registered there, because Rust has no annotation to inject, and a
  body registered with plain `handler`/`before`/`after` ignores it.

## What the plan closed

`examples/invoice-rs` takes the plan where its Python twin does (`new`, `send`,
`pay`, and the `announce` before hook that reads `ctx.dry`), and
`conformance/invoices/script.json` gained a `dry-run` scenario: seven steps that
record writes and then prove the ledger is untouched. `known-differences.json`
no longer lists anything as unexercised, so the whole surface is compared. What
remains in the file is TASK-74: the framework's own table and error tree.
