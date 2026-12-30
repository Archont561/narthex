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
`crates/narthex-tools` provides the Rust Cargo subcommand for the developer
tools. The Python distribution ships the direct `narthex` console script; the
Rust crate ships `[[bin]] name = "cargo-narthex"`, so `cargo install
narthex-tools` provides `cargo narthex` without installing a direct Rust
`narthex` command. It is written as a consumer of the public `narthex` surface
-- the dogfood that catches an awkward API before anything reaches crates.io
-- and it is TASK-38's "Rust example app passes the unmodified suite" as a
living instance. `publish = true` enables the normal Cargo publication path;
this change does not publish a registry version by itself.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `crates/narthex-tools` exists with `[[bin]] name = "cargo-narthex"`, `publish = true`, and a dependency on `narthex` (with `cli`) and nothing else from the workspace
- [x] #2 `main` is a thin Cargo argv adapter over `narthex::run_with_args`, and `ToolsApp` registers at least one real command through the authoring API -- builder or macros, never raw argv handling
- [x] #3 the workspace gate builds and tests it, and the suite passes unmodified with it as a member -- TASK-38 AC#2's living instance
- [x] #4 installing from the path yields `cargo-narthex` and supports `cargo narthex`; it yields no direct Rust `narthex` command, and the metacrate ships no binary
<!-- AC:END -->

# Reconciliation

Reconciled command ownership: Python `narthex-tools` owns the direct `narthex`
console script. Rust `narthex-tools` owns only `cargo-narthex`, invoked as
`cargo narthex`; there is no direct Rust `narthex` command. This avoids an
executable collision while retaining the public-authoring dogfood.
`publish = true` enables the Cargo publication path; no registry version is
published by this reconciliation.

# Notes

`ToolsApp` registers the real `version` command through the public builder, and
`main` removes Cargo's dispatcher prefix before delegating to
`narthex::run_with_args::<ToolsApp>()`. Binary-level tests execute both the
direct `cargo-narthex` form and the Cargo-prefixed form, and check the help
declaration. The crate's only workspace dependency remains `narthex` with
`cli`; the scaffold's unused-dependency lint allowance is gone now that the
dependency is used.

Verified with `cargo test --workspace --offline` (with the profile's
`libpython` on `LD_LIBRARY_PATH`) and
`cargo fmt -p narthex -p narthex-tools -- --check`. An offline path installation
into an isolated root produced only `bin/cargo-narthex`; direct
`cargo-narthex version`/`--version` and `cargo narthex version`/`--version`
succeeded. The earlier direct `bin/narthex` verification is superseded by this
reconciliation.
