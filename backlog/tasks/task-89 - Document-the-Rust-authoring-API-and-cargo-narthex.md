---
id: TASK-89
title: Document the Rust authoring API and cargo narthex
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - docs
milestone: m-7
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-20 - The-public-API.md
priority: high
type: docs
ordinal: 75300
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The README and the docs site's scope page state that Rust authors can use the
`narthex` crate and the `cargo-narthex` developer command, and both exist and
are tested: the `narthex` facade crate in `crates/narthex/`, the
`cargo-narthex` binary in `crates/narthex-tools`, and the runnable
`examples/invoice-rs/`. The Rust API is documented only in rustdoc, which most
readers do not open. The reader-facing docs site -- which the docs README calls
"the canonical tutorial and API guide" -- is entirely Python:
`docs/src/content/docs/reference/api-reference.md` is Python-only,
`docs/src/content/docs/reference/toolchain.mdx` documents only the Python
`narthex` console script, the tutorial
(`docs/src/content/docs/tutorials/ten-minute-cli.md`) is Python-only, and a
search of `docs/src/content/` returns no mention of `cargo narthex`,
`cargo-narthex`, or `cargo install`. For a stated audience, this is the
highest-value documentation gap in the 0.2.0 tree.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add a reader-facing Rust authoring reference to the docs site that
  covers the `narthex` crate's builder and macro surface, mirroring the Python
  API reference's structure and using the existing rustdoc examples as the
  source.
- [ ] #2 Document the `cargo narthex` developer command (the `cargo-narthex`
  binary) in the toolchain reference, alongside the Python `narthex` command,
  including how to install it and what it provides.
- [ ] #3 Add a Rust path to the tutorial or a how-to that builds a small
  command-line app from an empty directory with `cargo`, so a Rust reader has
  the same end-to-end entry point a Python reader has.
- [ ] #4 The new pages build in the Fumadocs site and the docs gates
  (`docs:build`, markdown and links checks) stay green.
<!-- AC:END -->

# Reconciliation

Not started. The Rust API is specified in doc-13 and doc-30 and exercised by
`crates/narthex/tests/` and `examples/invoice-rs/`, so the task is to move that
existing, tested surface into the reader-facing docs rather than to design new
behavior. The generated Python API pages under
`docs/src/content/docs/reference/python-api/` are excluded from markdown linting
and must not be edited by hand; the Rust reference should be authored directly,
not generated from the same pipeline.
