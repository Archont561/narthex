---
id: TASK-68
title: Add the narthex-tools binary crate
status: Done
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
labels:
  - rust
  - packaging
milestone: m-3
dependencies:
  - TASK-67
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: medium
type: task
ordinal: 68000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`crates/narthex-tools` mirrors `packages/narthex-tools`: the Python
distribution ships the `narthex` console script, the crate ships
`[[bin]] name = "narthex"`, so `cargo install narthex-tools` claims the same
command in the second ecosystem (TASK-45's name-claiming extends here). It is
written as a consumer of the public `narthex` surface -- the dogfood that
catches an awkward API before anything reaches crates.io -- and it is
TASK-38's "Rust example app passes the unmodified suite" as a living instance.
`publish = false` until the launcher (TASK-42) and the publish story settle;
one line flips it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `crates/narthex-tools` exists with `[[bin]] name = "narthex"`, `publish = false`, and a dependency on `narthex` (with `cli`) and nothing else from the workspace
- [x] #2 `main` is one line (`cli_main!` or `narthex::run`) and `ToolsApp` registers at least one real command through the authoring API -- builder or macros, never raw argv handling
- [x] #3 the workspace gate builds and tests it, and the suite passes unmodified with it as a member -- TASK-38 AC#2's living instance
- [x] #4 installing from the path yields the `narthex` command with no collision: the metacrate ships no binary
<!-- AC:END -->

# Notes

`ToolsApp` registers the real `version` command through the public builder, and
`main` delegates to `narthex::run::<ToolsApp>()`. Binary-level tests execute
that command and check its help declaration. The crate's only workspace
dependency remains `narthex` with `cli`; the scaffold's unused-dependency lint
allowance is gone now that the dependency is used.

Verified with `crossgrain run rust-test`, `rust-lint` and `rust-features`, plus
`python -m pytest tools/tests -q` (118 passed). An offline path installation
into an isolated root produced `bin/narthex`; both `narthex version` and
`narthex --version` succeeded.
