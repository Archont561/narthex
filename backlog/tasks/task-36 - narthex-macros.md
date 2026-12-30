---
id: TASK-36
title: narthex-macros
status: Done
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-22T00:00:00Z'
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
- [x] #1 #[app], #[commands], #[command], #[option] and #[argument] produce the same IR as the builder
- [x] #2 Doc comments become summaries and descriptions
- [x] #3 Compile-fail fixtures produce clear errors that point at the author's code
- [x] #4 Custom types work through a Schema derive
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The attribute macros, Schema derive, and compile-fail fixtures are implemented.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
