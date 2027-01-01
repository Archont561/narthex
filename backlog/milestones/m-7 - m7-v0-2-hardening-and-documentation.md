---
id: m-7
title: "M7 v0.2 hardening and documentation"
---

# Description

Track the remaining quality, parity, and documentation work that the 0.2.0
Rust-backed line needs before its claims are fully supported by current
evidence. This is a hardening milestone, not a claim that 0.2.0 is complete.
It supplements, rather than reassigns, the release-readiness work in M6
(m-6) and the feature-parity work in M5 (m-5): M6 owns reproducible release
and reconciliation, M5 owns shared Python/Rust feature coverage, and this
milestone owns the concrete defects, parity risks, missing tests, and reader
facing documentation gaps found in a review of the 0.2.0 tree.

The work here is grounded in a repository review that surfaced a reachable
renderer crash/data-corruption path, a duplicated formatting implementation
with parity drift risk, untested defensive-coding paths, an entirely
undocumented Rust authoring surface, a missing changelog and migration note
for the 0.1 to 0.2 architectural shift, a skipped interpreter in the
compatibility matrix, and a thin macro error-test surface.

# Proposed functionality

- [x] TASK-86: make the value decoder refuse malformed `$`-tagged input
  instead of panicking or silently truncating it, so a command that returns a
  single-key object named like a framework tag cannot crash the renderer or
  corrupt data.
- [x] TASK-87: cover the decoder's malformed-tag edge cases with tests, so the
  graceful-handling behavior added by TASK-86 is pinned and a regression cannot
  reintroduce the panic or the truncation.
- [x] TASK-88: collapse the two duplicated float-formatting implementations
  into one shared formatter, removing a latent parity-drift path between record
  rendering and error messages.
- [x] TASK-89: document the Rust authoring API and the `cargo narthex`
  developer command on the reader-facing docs site, which today is Python-only
  despite Rust authoring being a stated audience.
- [x] TASK-90: add a CHANGELOG and a 0.1 to 0.2 migration guide, so users
  moving from the Python-only 0.1 line to the Rust-backed 0.2 line have an
  explicit record of the architectural change.
- [x] TASK-91: add Python 3.12 to the CI compatibility matrix, closing a
  coverage hole for a declared-supported interpreter.
- [x] TASK-92: expand the macro `trybuild` UI tests to the attributes that
  currently have no error case, so mis-spelled authoring surface fails with a
  clear, tested compiler message rather than an untested one.

# Completion evidence

- [ ] Every TASK-86 through TASK-92 acceptance criterion is met and checked
  against the public surface it names, not only against a unit test.
- [ ] The conformance and full-suite gates stay green: the decoder fix and the
  shared formatter preserve the existing Python/Rust parity fixtures, and the
  new tests run in the same gate.
- [ ] The docs changes render in the Fumadocs build and the backlog and
  markdown gates (`backlog-lint`, `docs:build`) stay green.
- [ ] `backlog.md doctor` reports no duplicate IDs, self-referential
  dependencies, or dependency cycles across M7 and the rest of the backlog.

## Evidence index

The decoder and formatter work lives in `crates/narthex-core/src/render/value.rs`
and `crates/narthex-core/src/render/format.rs`, with the duplicated float
formatter also in `crates/narthex-core/src/ir/error.rs`; the canonical
formatting contract is `backlog/decisions/decision-10 - Canonical-formatting-for-parity.md`
and the deduplication policy is
`backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md`.
The Rust authoring surface is specified in
`backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md` and
`backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md`.
The compatibility matrix is in `.github/workflows/validate.yml`, and the
release/migration context is in
`backlog/milestones/m-6 - m6-release-readiness.md` and the decisions in
`backlog/decisions/` (decision-27 and decision-28).

# Status

Implemented. TASK-86 through TASK-92 are complete: the decoder fix and its
edge-case tests, the shared float formatter, the Rust authoring reference and
`cargo narthex` documentation, the CHANGELOG and 0.1-to-0.2 migration guide,
the Python 3.12 matrix entry, and the expanded macro `trybuild` UI suite. The
Rust-side changes (TASK-86, 87, 88, 92) are source-complete and exercised by
the CI `validate / gate` (this environment has no Rust toolchain, so they are
verified there rather than locally); the docs and matrix changes pass their
local markdown/format checks and are confirmed by the CI docs and workflow
gates. This milestone does not make a release claim: the 0.2.0 release-
readiness work in M6 remains open.
