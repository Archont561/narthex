---
id: TASK-92
title: Expand macro trybuild UI tests
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - testing
milestone: m-7
dependencies: []
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: low
type: testing
ordinal: 75600
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The `narthex-macros` crate supports a broad authoring surface -- `#[app]`,
`#[commands]`, `#[command]`, `#[argument]`, `#[option]`, `#[depend]`,
`#[before]`, `#[after]`, `#[provider]`, `#[renderer]`, and `#[command(plan)]` --
but its `trybuild` UI suite in `crates/narthex-macros/tests/ui/` has only five
error cases: `app-needs-name`, `wrong-return-type`, `command-outside-impl`,
`unknown-command-argument`, and `unmarked-parameter`. The attributes that
carry arguments or declare app-level bodies have no error case, so a
mis-spelled argument or a misplaced marker surfaces as a raw compiler error the
suite never pins. The macro surface is the Rust author's first contact with the
framework, and untested error paths there are the most likely place for a
confusing message to slip through.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add `trybuild` UI cases for the attribute arguments that currently have
  no error case, including at least `#[depend]` name/qualname mistakes and a
  mis-spelled `#[command]` argument.
- [ ] #2 Add cases for misplaced app-level markers (`#[before]`, `#[after]`,
  `#[provider]`, `#[renderer]`) used outside the expected position, pinning the
  compiler message the author sees.
- [ ] #3 Each new case has a stable `.stderr` snapshot, and the `trybuild`
  suite passes as a whole.
- [ ] #4 The added cases do not regress the existing five, and the macro
  feature-mode suites stay green.
<!-- AC:END -->

# Reconciliation

Not started. The `trybuild` snapshots are version-sensitive to the compiler's
error wording, so the snapshots must be generated against the pinned toolchain
in `rust-toolchain.toml` and regenerated deliberately when the toolchain moves,
rather than updated opportunistically. The cases should assert the *intent* of
each error (which attribute, which argument) so a compiler-wording change does
not silently weaken the contract.
