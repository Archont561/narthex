---
id: TASK-74
title: Draw the framework's own tables and errors the way the reference does
status: To Do
assignee: []
created_date: '2026-12-27T00:00:00Z'
updated_date: '2026-12-27T00:00:00Z'
labels:
  - rust
  - authoring
milestone: m-3
dependencies:
  - TASK-38
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: medium
type: task
ordinal: 74000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The differential harness runs both invoice apps over one script and compares the
exit code, both streams and the ledger. Everything the apps themselves say now
matches, with the app-declared renderers declared as TASK-72's to port. What
still differs is what the *framework* draws on its own:

- **a table.** `report` and `summary` lay rows out themselves; Python draws the
  box table, the Rust engine draws the plain grid. The rows and their alignment
  agree, the borders do not.
- **an error.** Python draws the error and its hint as a tree under the app's
  name; the Rust engine prints the same words indented under the app's name.

Both are presentation the engine owns rather than the app, so neither can be
declared away by an app-declared renderer: it is the two engines' own drawing
that has to converge. `conformance/invoices/known-differences.json` names each
step and channel today, and an entry that stops differing fails the harness, so
the file asks for this rather than tolerating it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 a table is drawn as the reference draws it, borders and padding included
- [ ] #2 a failure and its hint are drawn as the reference draws them, under the app's name
- [ ] #3 the entries `conformance/invoices/known-differences.json` lists for these channels are deleted, and the harness passes with them gone
<!-- AC:END -->
