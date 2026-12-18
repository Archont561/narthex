---
id: TASK-38
title: Rust docs, example and publish
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - rust
  - docs
  - packaging
milestone: m-3
dependencies:
  - TASK-37
priority: medium
type: docs
ordinal: 38000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust workspace is a deliverable in its own right: it needs docs, an example, and -- for the library crates -- publication. The Python distribution ships wheels (task-41); crates.io serves Rust consumers.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 narthex-core, narthex-macros and narthex are published to crates.io; narthex-py ships as wheels, not as a crate
- [ ] #2 A Rust example app passes the unmodified suite
- [ ] #3 The crate docs cover the builder, the macros and the Host trait
- [ ] #4 The README shows the same command as the Python README
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet. The description and criteria above are rewritten for
the PyO3 shape.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
