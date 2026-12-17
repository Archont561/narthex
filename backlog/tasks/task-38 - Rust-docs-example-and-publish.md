---
id: TASK-38
title: Rust docs, example and publish
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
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
The Rust library is a deliverable in its own right: it needs docs, an example and published crates.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 narthex-core, narthex-macros and narthex are published to crates.io
- [ ] #2 A Rust example app passes the unmodified suite
- [ ] #3 The crate docs cover the builder, the macros and the Host trait
- [ ] #4 The README shows the same command as the Python README
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
