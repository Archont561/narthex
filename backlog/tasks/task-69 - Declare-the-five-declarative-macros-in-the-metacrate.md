---
id: TASK-69
title: Declare the five declarative macros in the metacrate
status: To Do
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
labels:
  - rust
  - api
milestone: m-3
dependencies:
  - TASK-35
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: medium
type: task
ordinal: 69000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Five declarative macros live in the metacrate's `src/macros.rs`, not in
`narthex-macros` (a proc-macro crate's export path for `macro_rules!` is
awkward at best, and users already depend on `narthex`). The dividing line is
mechanical: sugar over expressions and literal token shapes is `macro_rules!`;
anything reading signatures, types or doc comments is TASK-36's proc-macro.
Every macro is a thin expansion over a real function or builder call, so the
API underneath works without macros at all -- the embedder rule from doc-30.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `cli_main!` (under feature `cli`) expands to `fn main() -> ExitCode { narthex::run::<App>() }`, and `usage_error!` / `refused!` / `not_found!` / `conflict!` build `Failure` kinds carrying decision-7's exit codes -- no subclass can claim a framework-owned code
- [ ] #2 `ir!`, `option!` and `argument!` emit contract-1 data, with a golden test proving byte-identical output to the builder's IR
- [ ] #3 `assert_run!` wraps the testing seam (code, records, out, err), and the interim `command!` expands to builder calls, marked temporary until TASK-36 lands
- [ ] #4 each macro is documented as spelling over an API, and every underlying call is exercised without its macro in the suite
<!-- AC:END -->
