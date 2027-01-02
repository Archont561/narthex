---
id: TASK-99
title: Publish docs.rs metadata and reach reference parity
status: In Progress
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2027-01-02T00:00:00Z'
labels:
  - rust
  - docs
milestone: m-8
dependencies:
  - TASK-38
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: docs
ordinal: 76300
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-38's third criterion covered the crate docs -- the builder, the macros and
the `Host` trait -- and closed. What it did not cover is where those docs are
read. No crate in the workspace carries `[package.metadata.docs.rs]`, so a
published crate's documentation is built by whatever features docs.rs guesses,
and the facade's default features include `cli` and `macros`: a reader who lands
on the page for a feature-gated item may see it as absent, or see the crate fail
to document at all.

The other half is depth. The Python reference is generated from the runtime and
covers the full surface a Python author touches. `rust-api.mdx` on the docs site
was written to introduce the Rust surface, not to answer for it, and the two
faces are supposed to be equal. An author who moves from one face to the other
should not have to change manuals.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Each published crate carries `[package.metadata.docs.rs]` with the features its documentation needs, so a docs.rs build covers the surface rather than the default guess, and `all-features` or an explicit list is a recorded choice
- [ ] #2 A docs.rs build of the published versions succeeds, and the build is verified rather than assumed -- a link to the built page for the release the milestone targets
- [ ] #3 `rust-api.mdx` covers the builder, the macros, the `Host` trait and the service groups to the depth of the Python reference: every public item a Rust author can reach from `narthex`, `narthex-core` and `narthex-tools` has an entry with a signature and a runnable example
- [x] #4 Doc examples are compiled by the workspace's own tests -- `cargo test --doc` or an equivalent leg -- so an example cannot rot into a snippet that does not build
- [x] #5 `narthex-tools` documents `cargo narthex` the way the Python reference documents the `narthex` console script: the same fifteen commands, the same options, the same exit codes
- [ ] #6 The docs gate (`docs:check`, markdown and links) stays green, and the Rust pages are reachable from the docs navigation rather than orphaned
<!-- AC:END -->

# Notes

This depends on TASK-38's publication criterion, because a docs.rs link is only
proof for a published crate, and because `cargo test --doc` against a workspace
that has never been packaged can pass while the packaged crate fails.

The two faces share a manual in the sense that matters: a reader should be able
to look up `Option`, `Depends` or `App` in whichever reference they opened and
find the same answer.

# Progress

**Criterion #1 is done.** All four published crates carry
`[package.metadata.docs.rs] all-features = true`, with the reason beside it:
TASK-38's crate docs are already written, but a feature-gated item on a docs.rs
page built from the default features reads as absent, and a reader cannot tell
that from "does not exist". `narthex-py` stays out: it is `publish = false` and
ships as a wheel, so docs.rs never builds it.

Criterion #2 waits for the publication this milestone's entry ticket names.
Criteria #3 to #6 are the writing: the reference depth, compiled doc examples,
the `cargo narthex` page and the navigation.
**Criterion #4 is done, and #6 is measured.** The page's examples are no longer
only on the page.

- `tools/src/narthex_repo/rust_api_examples.py` lifts every ```rust fence out of
  `docs/src/content/docs/reference/rust-api.mdx` and writes
  `crates/narthex/tests/rust_api_examples.rs`: one `#[test]` per fence, named
  after the heading it sits under. The file is formatted with `rustfmt` before it
  is written, so `cargo fmt --check` has nothing to say about a generated file,
  and the check formats the expected text the same way rather than comparing a
  file with a template.
- The leg that runs them is the workspace's own: `cargo test --workspace` already
  collects `crates/narthex/tests/`, so an example that stops compiling, or stops
  answering what it asserts, fails `rust-test` rather than sitting on the page.
  `crossgrain run rust-api-examples` rewrites the file and the new
  `rust-api-examples-check` gate fails when the page and the file disagree; both
  are named in `check-deps`, so the gate is what keeps them together.
- All eight fences were rewritten to be complete programs rather than fragments
  -- a command declaration assembled into an app and run with `run_with`, a
  settings model read back through its fields, an agent surface checked by the
  group it mounts, a location read out of the document. Their tests are
  `app`, `commands`, `inputs`, `settings`, `agents`,
  `where_a_declaration_is_written`, `the_macros` and `the_macros_2`.
- `tools/tests/test_rust_api_examples.py` pins the extraction and both answers:
  the heading a test is named for, the numbering of a second fence under one
  heading, the feature gate on the generated file, and the drift in each
  direction -- a missing file, a page that moved, a page that does not parse, a
  machine without `rustfmt`.
- #6 was checked rather than assumed: `docs/src/content/docs/reference/meta.json`
  lists `toolchain`, `api-reference`, `rust-api` and `python-api`, and a walk of
  the docs tree finds no page or directory outside a `meta.json` nav. The new
  page material stays inside `rust-api.mdx`, so nothing is orphaned by it.

What is left of this task is the writing: #3 (the reference depth, which the
machinery above now checks as it lands) and #5 (the `cargo narthex` page at the
depth of the Python console reference). #2 stays blocked on publication.
**Criterion #5 is done.** `docs/src/content/docs/reference/cargo-narthex.mdx` is
the Rust command one command at a time, and `reference/meta.json` puts it beside
the toolchain page in the nav.

- The page carries what a reference needs and an overview cannot: the
  invocation from a registry install and from a checkout, what a target is and
  how `--target` and `--path` resolve (an IR JSON file, a `Cargo.toml`, or one of
  three manifest locations inside a directory), the ten global options, the
  status table the framework answers with (`0`, `1`, `2`, `3`, `4`, `5`, `130`,
  `141`), and one section per command with its synopsis, its own options and
  defaults, what it prints, and the statuses it exits with.
- Every claim came off the binary rather than out of the declaration: the
  transcripts are runs of `target/debug/cargo-narthex` against the toolkit's own
  dogfood target, so `check`'s `narthex: ok, 20 command(s), 48 input(s)`, the
  `manifest --check` drift at exit 5, `explain`'s key/value report, `new
  --dry-run`'s seven files, the `clients` refusal for an unknown language and
  `run`'s not-found at exit 4 are the tool's own words and statuses.
- `crates/narthex-tools/tests/cli.rs` holds the page and the binary to each
  other: every command the binary declares needs its heading (or its row, for
  `shell`'s sub-commands), every heading must name a command the binary has,
  every option each command's own `--help` prints must appear on the page, and
  the status table must carry all eight codes. The page cannot drift from the
  command set without a failing test.
- The work found a hole worth fixing: the crate built `narthex` with `cli` and
  `macros` only, so the `shell` group it mounts answered `shell needs the
  session feature of narthex`. The toolkit now enables `session`, and the page's
  piped `version` transcript is a real session rather than a command that
  refuses.

What remains of TASK-99 is #3, the reference depth of `rust-api.mdx`; #2 stays
blocked on publication.
