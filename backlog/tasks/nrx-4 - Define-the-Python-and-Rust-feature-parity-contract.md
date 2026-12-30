---
id: NRX-4
title: Define the Python and Rust feature-parity contract
status: To Do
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
- [ ] #1 A versioned feature matrix records every proposed runtime and developer-tools feature and its Python and Rust ownership.
- [ ] #2 Every shared feature has a conformance scenario covering exit codes, records, stdout, stderr, and IR or manifest output; language-specific features have explicit Host SPI ownership.
- [ ] #3 The matrix is linked from milestone m-5 and makes missing or untested shared coverage visible.
<!-- AC:END -->
