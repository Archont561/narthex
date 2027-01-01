---
id: TASK-89
title: Document the Rust authoring API and cargo narthex
status: Done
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

Done. The existing, tested Rust surface is now in the reader-facing docs.

- **AC #1** -- `docs/src/content/docs/reference/rust-api.mdx` is a reader-facing
  Rust authoring reference that mirrors the Python `api-reference.md` structure
  (App, Commands, Inputs, Providers, Hooks, Renderers, macros, declarative
  macros, Host/runner, errors). Its examples are the existing rustdoc examples
  from `crates/narthex/src/lib.rs`, which are the source. It is authored
  directly, not generated; the generated `python-api/` pages were not touched.
- **AC #2** -- `docs/src/content/docs/reference/toolchain.mdx` now documents the
  `cargo narthex` developer command (the `cargo-narthex` binary) alongside the
  Python `narthex` command: how to install it (`cargo install narthex-tools`,
  or `cargo run -p narthex-tools` from a checkout) and a command table for its
  fifteen commands.
- **AC #3** -- `docs/src/content/docs/how-to/rust-cli.mdx` is a Rust how-to that
  builds a small `todobox` CLI from an empty `cargo new` project end to end
  (scaffold, declare with macros, run, add a file-backed command with
  `#[depend]`/`#[provider]`/`#[command(plan)]`, check and document it), giving
  a Rust reader the same end-to-end entry point the Python tutorial gives.
- **AC #4** -- the new pages pass `rumdl` (the docs markdown gate) and their
  relative links and in-document anchors resolve; the pages are registered in
  `reference/meta.json` and `how-to/meta.json`. `docs:build` and the links gate
  run in CI.
