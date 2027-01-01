# Changelog

All notable changes to Narthex are documented here. This file follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) conventions, and the
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release entry is appended below the `Unreleased` section as the release
workflow signs a version off. The `Unreleased` section records changes landed
on the development line that have no released version yet.

## Unreleased

The checkout is the **0.2.0 Rust-backed development line**. Released
distributions may be earlier; check the registry for the version you install.
The 0.2.0 release is not yet signed off — the release-readiness work tracked in
the M6 milestone (wheel matrix, native launcher, release smoke tests) is still
open — so the entries below describe the development line, not a released
0.2.0.

### Changed

- **The core is now Rust, reached through PyO3.** The portable engine — the IR
  and its validation, the argv grammar, help and errors, renderers, and the
  policy/dependency/pipeline — lives in the `crates/` Rust workspace and is
  reached from Python through a native extension (PyO3, abi3, built with
  maturin). This supersedes decision-27 ("narthex is Python-only; there is no
  Rust core"); see [decision-28](backlog/decisions/decision-28%20-%20narthex-0.2-is-Rust-based-the-core-moves-through-PyO3.md)
  and the [0.1 to 0.2 migration guide](docs/src/content/docs/how-to/migrate-0.1-to-0.2.mdx).
- **A native extension is now required.** There is no Python fallback engine:
  a Narthex installation without the native extension cannot run. This is the
  release-readiness decision recorded in the M6 milestone.
- **Python keeps the authoring and reflection layer.** Reflection over typed
  Python (`get_type_hints`, `inspect.signature`), the CLI wiring, and terminal
  and pipe I/O remain Python-side; Rust never reimplements CPython's typing
  semantics. The IR plus the Host SPI is the boundary between the two.
- **A Rust authoring surface is now available.** Rust authors can build apps
  with the `narthex` crate (builder and attribute macros) and drive them with
  the `cargo-narthex` developer command. See the
  [Rust API reference](docs/src/content/docs/reference/rust-api.mdx) and the
  [Rust CLI how-to](docs/src/content/docs/how-to/rust-cli.mdx).
- **The version line moves to 0.2.** `v0.1.1` was never cut; 0.2 supersedes it.

### Added

- A Rust workspace (`crates/`): `narthex-core` (the portable engine),
  `narthex-macros` (attribute macros), `narthex` (the facade crate a Rust
  author names), `narthex-py` (the PyO3 binding), and `narthex-tools` (the
  `cargo-narthex` developer command).
- Cross-surface conformance records under `conformance/`, which arbitrate the
  Python and Rust engines byte for byte against the same goldens.
- A [Rust authoring reference](docs/src/content/docs/reference/rust-api.mdx),
  a [Rust CLI how-to](docs/src/content/docs/how-to/rust-cli.mdx), and this
  changelog and migration guide on the docs site.
- A `rust-package` gate leg that packages the four publishable crates — with
  `crates-io` patched at the tree, since the registry holds no 0.2.0 of them
  between releases — and reads every archive back, so a release cannot discover
  a missing README, a kept `path` dependency or a manifest crates.io would
  refuse only at the tag.

### Fixed

- **A command line no longer aborts while the interpreter shuts down.** The
  native binding drives its futures on a Tokio runtime it owns and shuts that
  runtime down from an `atexit` hook, with the GIL released, so no worker is
  still entering Python when finalization begins. A process could previously
  die of `PyGILState_Release: thread state ... must be current when releasing`
  after the command had already answered, intermittently and only on Linux.

### Preserved

- The Python public API (`narthex`) and the command, help, `--json`, and MCP
  surfaces are unchanged: one declaration still yields the command, its help,
  its machine surface, and the MCP tool. The
  [Python API reference](docs/src/content/docs/reference/api-reference.md)
  and the [conformance matrix](conformance/feature-matrix.json) describe what
  is preserved and what is shared between the two engines.
- The commands-only scope (decision-26): no HTTP surface, ever. The second
  surface remains MCP tools for agents.

## 0.1.0

The Python-only line: a single Python package with a typed declaration
surface, command help and `--json` output, shell completion, and MCP tools for
agents. This is the line that 0.2 supersedes; see
[decision-27](backlog/decisions/decision-27%20-%20narthex-is-Python-only-there-is-no-Rust-core.md)
for the measurement behind the later Rust-backed direction.
