---
id: TASK-70
title: Provision the cargo tooling through pixi.lock
status: Done
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
labels:
  - rust
  - security
milestone: m-3
dependencies: []
documentation:
  - backlog/docs/doc-32 - Rust-crates-what-to-adopt-what-to-build.md
priority: medium
type: task
ordinal: 70000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`rust_gate` uses the Python Pixi environment's cargo-audit, cargo-deny and
cargo-llvm-cov binaries. Their prebuilt conda-forge packages are declared in
pixi.toml and resolved in pixi.lock, removing first-use Cargo installs and
network fetches outside the lock. The audit task retains the system-cc linker
setting as configuration; the provisioned binary does not compile at run time.

cargo-strata remains a deliberate exception: conda-forge has no cargo-strata
package. It is restored with
`cargo install cargo-strata --version 0.5.2 --locked` and run with
`cargo strata check`; it is not invented in pixi.lock. Its version remains
explicitly pinned in rust_gate.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 cargo-audit, cargo-deny and cargo-llvm-cov are declared in pixi.toml and resolved in pixi.lock, regenerated in a pixi-enabled environment; cargo-strata is the explicit Cargo exception
- [x] #2 `rust_gate` uses the environment's binaries for those three tools and their first-use install paths are removed; cargo-strata retains its Cargo restore/run path, and the cargo-audit system-cc setting is carried into the audit task environment instead
- [x] #3 the gate and security.yml pass with the provisioned tools -- the three Pixi tools do not compile at run time; cargo-strata follows the Cargo exception
- [x] #4 Pixi versions are pinned by the lock and managed by Renovate's pixi group; cargo-strata's Cargo version remains explicitly pinned
<!-- AC:END -->
