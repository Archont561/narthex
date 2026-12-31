---
id: TASK-78
title: Define the Python and Rust feature-parity contract
status: Done
assignee: []
created_date: '2026-12-30T17:23:06Z'
labels:
  - rust
  - python
  - conformance
milestone: m-5
dependencies: []
documentation:
  - backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md
  - >-
    backlog/decisions/decision-28 -
    narthex-0.2-is-Rust-based-the-core-moves-through-PyO3.md
priority: medium
type: task
ordinal: 4000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the milestone-level contract that says which proposed runtime and developer-tools features must exist in both Python and Rust, and how each shared feature is tested. Build on TASK-37 and the existing differential harness rather than treating crate publication as parity.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A versioned feature matrix records every proposed runtime and developer-tools feature and its Python and Rust ownership.
- [x] #2 Every shared feature has a conformance scenario covering exit codes, records, stdout, stderr, and IR or manifest output; language-specific features have explicit Host SPI ownership.
- [x] #3 The matrix is linked from milestone m-5 and makes missing or untested shared coverage visible.
<!-- AC:END -->

## Reconciliation

`conformance/feature-matrix.json` is schema version 1 under decision-28. Its
shared rows name the scenario, suite, six compared channels, owners, and
evidence. Its `python_host` rows name the Python service owner and Host SPI
boundary instead of presenting Python-only settings, shell, agents, or
developer-tool process features as shared runtime implementations. Tool rows
now distinguish the Python `narthex` console, Rust `cargo-narthex`, and native
scaffolding/client generation without claiming cross-entry-point parity. The
schema gate is `tools/tests/test_feature_matrix.py`; milestone m-5 links the
matrix and generated differential reports. The historical consolidated
`target/parity/final-report.json` (68/68 identical) is not current toolkit or
release evidence.
