---
id: TASK-38
title: Rust docs, example and publish
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-31T00:00:00Z'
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

## What the archives had never been asked

A rehearsal does not publish, and `crates` is tag-only, so until now nothing had
built the archives the first tag would send: a README left outside a crate, a
requirement that kept its `path`, or a manifest without the licence crates.io
insists on would have been discovered at the release, not before it. The gate
now answers that. `rust-package` (`narthex_repo.crates_package`) packages each
of the four with `cargo package --no-verify` and reads every archive back:
README inside, manifest naming the workspace version, `description` and
`license` present, no dependency still carrying a `path`, and `narthex-py`
still refusing the registry. Two facts shaped how it runs, both found by
running it: `cargo package` resolves the packaged manifest against the
registry before it writes an archive, so between releases every dependent crate
stopped at "failed to prepare local package for uploading" until `crates-io`
was patched at this tree -- the same sources, at the versions the tag would
send, and `--offline` is no substitute because it drops the index the archive's
requirements are read against. And `--no-verify` leaves the archive's own build
to `cargo publish`, the step the registry asks for, in dependency order, where
the index-lag retry waits for it (doc-30 section 2.1).

## What #1 still needs, and from whom

Two things, neither of them code:

1. **crates.io trusted publishing**, configured for this repository: the
   publisher names the repository `Archont561/narthex`, the workflow file
   `.github/workflows/release.yml`, and the environment `crates`. The job's
   `environment: crates` is the name that configuration has to carry, and it is
   written down beside the exchange it has to match (doc-30 section 2.1).
2. **The tag.** `git tag v0.2.0 && git push origin v0.2.0` runs `release.yml`,
   which publishes both wheels (PyPI, `environment: pypi`) and the four crates,
   then creates the GitHub Release. The workspace version is already `0.2.0`,
   so the tag and the crates agree.

Until those two happen, #1 stays open by design: this task does not claim a
publication it did not observe.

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

# Entry ticket for the Rust face

Criterion #1 is the gate for milestone m-8 (decision-29), not a trailing
chore. `cargo narthex new` already generates a complete Rust application and
writes `narthex = "0.2"` into its `Cargo.toml`, so until the four crates are
published the documented onboarding path ends at a dependency that cannot
resolve. TASK-99 (docs.rs) and TASK-100 (the Rust tutorial) depend on this
criterion for the same reason: a docs.rs link proves nothing about an
unpublished crate, and a tutorial whose first command fails is worse than none.

Criteria #2 and #3 are closed and are not reopened by this note.
