---
id: TASK-72
title: Port app-declared renderers, templates and the plan to the Rust facade
status: To Do
assignee: []
created_date: '2026-12-27T00:00:00Z'
updated_date: '2026-12-27T00:00:00Z'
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
- [ ] #1 the pipeline asks the host for a registered renderer before it renders a record, per item for a list whose item type is the rendered one, nearest app first -- the semantics `runtime/invocation.py` implements
- [ ] #2 the facade offers the registration the builder is missing, and the IR it assembles carries the renderer rather than `Vec::new()`
- [ ] #3 a body can read the run's context, `dry_run` among it, so a Rust command declares its writes the way `plan: Plan` does in Python
- [ ] #4 the surfaces `conformance/invoices/known-differences.json` lists for the example stop differing, and their entries are deleted
<!-- AC:END -->
