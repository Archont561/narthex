---
id: TASK-25
title: 'Example: CRUD reference app'
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - example
milestone: m-2
dependencies:
  - TASK-24
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: medium
type: task
ordinal: 25000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A realistic app shows that the library is usable and becomes the acceptance case for v0.1.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- \[x\] #1 The app has six to eight commands with DI, middleware, all three renderers, a prompt and a secret
- \[x\] #2 It runs from a console script after pip install
- \[x\] #3 It passes the full scenario set
- \[x\] #4 Its README explains how to run it
<!-- AC:END -->

# Reconciliation

Nothing exists: there is no `examples/` directory.

# Reconciliation

Done: `examples/invoices/`, nine commands (`new`, `list`, `show`, `send`, `pay`,
`total`, `report`, `summary`, `whoami`), fourteen tests in the gate, and a README.

What the example found, which is the reason to write one:

- **`runtime/context.py` still imported `typing_extensions` unconditionally.** The
  task-28 work removed it from `app.py` and `group.py` and missed the third site, so
  a real `pip install --no-deps` on 3.13 died at `import narthex`. Nothing in the
  suite could see it: the sandbox has the package. Only installing it for real --
  into a venv with `--no-deps` -- showed it. Fixed, with the same guarded pattern.
- **`@app.cmd("list")` on a function called `list` breaks every later annotation.**
  A module-level `list` shadows the builtin, and `-> list[Invoice]` below it becomes
  `'function' object is not subscriptable`. The framework reports it as "cannot
  resolve the annotations of report", which names the symptom and not the cause. The
  example renamed the function; a better error message is a real task, not a fix.
- **A renderer keyed on `list` catches every list.** The first draft attached a
  template to `list`, routing both `report` and `summary` through it. The key is the
  *item* type when a renderer is per-item, so a shape of its own (`SummaryRow`) gets
  its renderer function; that function may call `ctx.render_template(...)`.
- **`ctx.console` is an object with `.print`, not a callable**, and **`ctx.dry_run()`
  is a context manager while `ctx.dry` is the boolean** -- both are easy to write
  wrong and both were written wrong here first.
- **`plan.add` does not exist**; the plan is `@plan.step(...)` decorators, and in a
  dry run the body does not run at all. The step text may therefore only name what
  the caller passed in: `{invoice.id}` fills with `None`.

The app passes `narthex check` (the framework's own linter) with no findings, which
is the smallest honest answer to "is this usable?" -- and `examples/` is now in
`testpaths`, so an example that rots fails the gate.
