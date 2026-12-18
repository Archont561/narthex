---
id: TASK-30
title: 'narthex-core: IR types, type system, validation'
status: To Do
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - rust
  - core
milestone: m-3
dependencies:
  - TASK-17
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 30000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust core starts with the parts that depend only on the IR: the types, the type system and validation. They can be checked with stage fixtures before any host code exists.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The IR types serialise to and from JSON identically to the Python implementation
- [ ] #2 Every v0 type parses, validates and formats according to the spec
- [ ] #3 The Rust stage runner passes the type fixtures
- [ ] #4 Unknown fields and invalid IR are rejected with the same messages as the schema validator
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
