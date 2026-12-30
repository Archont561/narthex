---
id: TASK-69
title: Declare the nine declarative macros in the metacrate
status: Done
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
Nine declarative macros live in the metacrate's `src/macros.rs`, not in
`narthex-macros` (a proc-macro crate's export path for `macro_rules!` is
awkward at best, and users already depend on `narthex`). The dividing line is
mechanical: sugar over expressions and literal token shapes is `macro_rules!`;
anything reading signatures, types or doc comments is TASK-36's proc-macro.
Every macro is a thin expansion over a real function or builder call, so the
API underneath works without macros at all -- the embedder rule from doc-30.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `cli_main!` (under feature `cli`) expands to `fn main() -> ExitCode { narthex::run::<App>() }`, and `usage_error!` / `refused!` / `not_found!` / `conflict!` build `Failure` kinds carrying decision-7's exit codes -- no subclass can claim a framework-owned code
- [x] #2 `ir!`, `option!` and `argument!` emit contract-1 data, with a golden test proving byte-identical output to the builder's IR
- [x] #3 `assert_run!` wraps the testing seam (code, records, out, err)
- [x] #4 each macro is documented as spelling over an API, and every underlying call is exercised without its macro in the suite
<!-- AC:END -->

# Reconciliation

The final set has nine exported declarative macros with the default features;
`cli_main!` and `assert_run!` remain behind `cli`. The original interim
`command!` criterion was superseded by the review decision to remove that
spelling because TASK-36's attribute macros are already Done. Authors use the
builder or the attribute-macro API instead. The review-added bare `type = ...`
alias was also removed; the existing `r#type = ...` spelling remains.
`assert_run!` uses the existing `run_with`, `Native`, `Line`, and `BufferSink`
testing seam, with no additional public runner.
