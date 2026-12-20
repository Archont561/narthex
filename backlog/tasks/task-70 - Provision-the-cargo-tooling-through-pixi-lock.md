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
`rust_gate` installs cargo-audit, cargo-deny, cargo-llvm-cov and cargo-strata
on first use -- a network fetch outside pixi.lock, which is the channel every
other tool in this repository travels through. clifacet proves all four exist
on conda-forge; provisioning them as pixi dependencies puts every binary under
the same lock, the same Renovate management and the same environment the rest
of the gate assumes. This needs a pixi-enabled environment to regenerate the
lock -- the research session that identified the gap could not reach
conda-forge -- which is why this is a task rather than a merged change.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 cargo-audit, cargo-deny, cargo-llvm-cov and cargo-strata are declared in pixi.toml and resolved in pixi.lock, regenerated in a pixi-enabled environment
- [ ] #2 `rust_gate` uses the environment's binaries and the first-use install paths are removed, with tool-specific link quirks (the cargo-audit system-cc config) carried into the environment instead
- [ ] #3 the gate and security.yml pass with the provisioned tools -- no tool compiles at run time
- [ ] #4 versions are pinned by the lock and managed by Renovate's pixi group from then on
<!-- AC:END -->
