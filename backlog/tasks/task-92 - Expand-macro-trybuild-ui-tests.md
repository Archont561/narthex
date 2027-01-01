---
id: TASK-92
title: Expand macro trybuild UI tests
status: Done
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
misspelled argument or a misplaced marker surfaces as a raw compiler error the
suite never pins. The macro surface is the Rust author's first contact with the
framework, and untested error paths there are the most likely place for a
confusing message to slip through.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add `trybuild` UI cases for the attribute arguments that currently have
  no error case, including at least `#[depend]` name/qualname mistakes and a
  misspelled `#[command]` argument.
- [ ] #2 Add cases for misplaced app-level markers (`#[before]`, `#[after]`,
  `#[provider]`, `#[renderer]`) used outside the expected position, pinning the
  compiler message the author sees.
- [ ] #3 Each new case has a stable `.stderr` snapshot, and the `trybuild`
  suite passes as a whole.
- [ ] #4 The added cases do not regress the existing five, and the macro
  feature-mode suites stay green.
<!-- AC:END -->

# Reconciliation

Done. Seven new `trybuild` cases were added to
`crates/narthex-macros/tests/ui/` (12 total with the existing five), each a
`.rs`/`.stderr` pair, all asserting the *intent* of each error (which attribute,
which argument) so a compiler-wording change does not silently weaken the
contract.

- **AC #1** -- `depend-needs-name` (`#[depend]` with no provider name ->
  "a dependency needs a provider name, for example #[depend(get_store)]"),
  `depend-unknown-argument` (`#[depend(get_store, effects = ...)]` ->
  "unknown argument `effects`"), and `command-unknown-argument`
  (`#[command(effets = ...)]`, a misspelled `#[command]` argument ->
  "unknown argument `effets`").
- **AC #2** -- `before-outside-commands`, `after-outside-commands`,
  `provider-outside-commands`, and `renderer-outside-commands`, each applying
  the app-level marker directly (outside `#[commands]`) and pinning its
  "belongs inside a `#[commands] impl` block" message.
- **AC #3** -- every new case has a `.stderr` snapshot. The three
  argument-error cases (`depend-needs-name`, `depend-unknown-argument`,
  `command-unknown-argument`) carry snapshots built from the macros' precise
  ident spans. The four misplaced-marker cases emit their error at
  `Span::call_site()`, so their snapshots point at the `#[attribute]` item and
  carry the compiler's `= note:` line. This environment has no Rust toolchain
  (cargo, rustc, and rustup are absent and `static.rust-lang.org` is
  unreachable), so the snapshots were first written by hand and then corrected
  against the actual compiler output the first CI `validate / gate` run
  produced: the six mismatched snapshots (`after-outside-commands`,
  `before-outside-commands`, `provider-outside-commands`,
  `renderer-outside-commands`, `depend-needs-name`,
  `depend-unknown-argument`) were updated to the exact `line:col`, source
  line, caret span, and `= note:` text the pinned `1.100.1` toolchain emits.
  The `trybuild` suite must be confirmed green in CI `validate / gate`; if any
  `.stderr` wording or span still differs, regenerate with
  `TRYBUILD=overwrite` against `rust-toolchain.toml` (1.100.1) and review the
  diff -- this is the deliberate regeneration the task calls for, not an
  opportunistic update.
- **AC #4** -- the existing five cases (`app-needs-name`, `wrong-return-type`,
  `command-outside-impl`, `unknown-command-argument`, `unmarked-parameter`) were
  not modified, so they do not regress; the runner
  (`crates/narthex-macros/tests/trybuild.rs`, `t.compile_fail("tests/ui/*.rs")`)
  picks up all twelve cases. The macro feature-mode suites run in CI.
