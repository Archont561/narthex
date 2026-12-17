---
id: TASK-36
title: narthex-macros
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - api
milestone: m-3
dependencies:
  - TASK-35
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 36000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The attribute macros are the Rust authoring experience: the signature is the interface, as in Python.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 #[app], #[commands], #[command], #[option] and #[argument] produce the same IR as the builder
- [ ] #2 Doc comments become summaries and descriptions
- [ ] #3 Compile-fail fixtures produce clear errors that point at the author's code
- [ ] #4 Custom types work through a Schema derive
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
