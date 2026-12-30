---
id: TASK-70
title: Provision the cargo tooling through pixi.lock
status: To Do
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
`rust_gate` installs cargo-audit, cargo-deny and cargo-llvm-cov on first use --
network fetches outside pixi.lock, which is the channel every other tool in
this repository travels through. Those three have prebuilt conda-forge
packages and belong in the same lock, Renovate group and environment as the
rest of the gate.

cargo-strata is a deliberate exception: conda-forge has no cargo-strata
package. Per the Cargo scope decision, it is restored with
`cargo install cargo-strata --version 0.5.2 --locked` and run with
`cargo strata check`; it is not invented in pixi.lock. The three Pixi
dependencies still need a real lock regeneration in a Pixi-enabled environment.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 cargo-audit, cargo-deny and cargo-llvm-cov are declared in pixi.toml and resolved in pixi.lock, regenerated in a pixi-enabled environment; cargo-strata is the explicit Cargo exception
- [ ] #2 `rust_gate` uses the environment's binaries for those three tools and their first-use install paths are removed; cargo-strata retains its Cargo restore/run path, and the cargo-audit system-cc setting is carried into the audit task environment instead
- [ ] #3 the gate and security.yml pass with the provisioned tools -- the three Pixi tools do not compile at run time; cargo-strata follows the Cargo exception
- [ ] #4 Pixi versions are pinned by the lock and managed by Renovate's pixi group; cargo-strata's Cargo version remains explicitly pinned
<!-- AC:END -->
