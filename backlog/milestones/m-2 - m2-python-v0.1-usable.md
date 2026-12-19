---
id: m-2
title: "M2 Python v0.1 usable"
---

# Description

Weeks 5–10. DI, middleware, async, signals, prompts, env binding, secrets, testing API, two examples, docs, packaging and the first PyPI release.

# Reconciliation

Reconciled 2026-12-03. DI, hooks, async, prompts, global flags, `Secret` and `narthex.testing` are done. Left: **env binding on an input and provenance** (task-22), the **two examples** (25, 26), **docs** (27), **packaging** (28 -- whose first criterion contradicts the package's Python floor and dependency set), and a **real golden set plus a frozen API** (29).

*Reconciled 2026-12-17: complete.* Every task of the milestone is Done. TASK-49,
the OpenCLI export, was the last -- landed 2026-12-17 with its golden, its
feature and its schema pin. The items the section above lists as left (env
binding, the examples, docs, packaging, the golden set) all closed in the weeks
after it was written; this line exists so the section above is read as the
history it is.

*Reconciled 2026-12-19: task-65 closed.* The plan API redesign -- inject the
plan, make `Plan` the context manager, execute steps where declared -- landed
2026-12-19 (PR #21, follow-up PR #22 removing `ctx.dry_run()`), and its status
line flipped with it. It was created after the note above was written, so the
milestone's last task is now Done and the section above reads as the history
it is.
