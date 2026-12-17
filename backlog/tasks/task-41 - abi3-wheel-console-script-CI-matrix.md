---
id: TASK-41
title: abi3 wheel, console script, CI matrix
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - packaging
milestone: m-4
dependencies:
  - TASK-40
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: low
type: chore
ordinal: 41000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust-backed package has to install everywhere the pure-Python one did, with a fallback when the extension is missing.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 maturin builds an abi3 wheel and a console script
- [ ] #2 CI builds wheels for Linux, macOS and Windows on x86_64 and arm64
- [ ] #3 The pure-Python engine is used when the extension is not available
- [ ] #4 The installed package passes the suite on every platform in the matrix
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
