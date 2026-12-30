---
id: TASK-38
title: Rust docs, example and publish
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-28T00:00:00Z'
labels:
  - rust
  - docs
  - packaging
milestone: m-3
dependencies:
  - TASK-37
priority: medium
type: docs
ordinal: 38000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust workspace is a deliverable in its own right: it needs docs, an example, and -- for the library crates -- publication. The Python distribution ships wheels (task-41); crates.io serves Rust consumers.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 narthex-core, narthex-macros, narthex and narthex-tools are published to crates.io; narthex-py ships as wheels, not as a crate
- [x] #2 A Rust example app passes the unmodified suite
- [x] #3 The crate docs cover the builder, the macros and the Host trait
- [x] #4 The README shows the same command as the Python README
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The Rust workspace and its crates now exist; the description and criteria above
are scoped to the remaining publication and parity work.

# Notes

The publish half of #1 is wired and waiting on its first tagged release: the
`crates` job in `release.yml` publishes `narthex-core`, `narthex-macros`,
`narthex` and `narthex-tools` over trusted publishing, and
`workflow_tasks crates-publish` holds the dependency order, the tag/version
check, the index-lag retry and the skip-if-present rule (doc-30 section 2.1).
The tools crate follows the facade because it consumes its public API. No
registry publication is claimed here; #1 stays open until a matching `v*` tag
actually publishes all four. The crates carry `description` and `README.md`
metadata for their registry pages. #2 and #4 remain untouched.

Criterion #2 has since grown its own answer, and it is a qualified one.
`examples/invoice-py`
is the reference app and `examples/invoice-rs` declares the same ledger with the
Rust authoring API, so the example app exists; `examples/conformance` runs the
pipeline suite as a program; and `crossgrain run invoices-parity` compares the
two apps over `conformance/invoices/script.json` -- exit code, both streams and
the ledger file. What the Rust facade cannot express yet (a registered renderer,
a template, a plan, a context a body can read) is declared with its reason in
`conformance/invoices/known-differences.json`, and TASK-72 is the port that
closes it. So #2 is met in the sense that matters -- the suite runs unmodified
against a Rust example -- and not in the sense of byte-identical human output,
which no Rust author can ask for until TASK-72 lands.

# Done without the publish

Three of the four criteria landed without a tag, and the fourth is described
above rather than closed. What "without publish" left out is only the registry:
the crates carry a `description` and a `README.md` now, so the publish step has
nothing to invent when the release comes.

**#2, the example app.** `examples/conformance` runs
`crates/narthex-core/tests/fixtures/pipeline/cases.json` unmodified -- all
twenty-one cases, compared on the exit code, the records, both streams and the
trace -- and CI runs it with the rest of `cargo test --workspace`. The
qualification above stands: byte-identical human output waits on TASK-72, and
the differential harness names each remaining difference instead of hiding it.

**#3, the crate docs.** `crates/narthex/src/lib.rs` now opens with three
sections -- the builder, the macros, the Host trait -- and the first two carry
examples that `cargo test --workspace` compiles and runs, so the documentation
cannot drift from the API without the gate noticing. The publishable crates
also carry the `description` and `README.md` their crates.io pages need, and
each README says which crate an author probably wants.

**#4, the README parity.** `examples/invoice-rs/README.md` now starts with the
command the Python README starts with, `new "Ada Lovelace" 1200`, run as
`cargo run --quiet -p invoice-rs -- new "Ada Lovelace" 1200`. Where the output
differs, the README says so and points at the declared difference rather than
pretending a table it cannot show; the record the crate does promise is shown
under `--json`, and the ledger is the same file byte for byte.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
