---
id: TASK-41
title: abi3 wheel, console script, CI matrix
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-18T00:00:00Z'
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

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
Maturin and the native wheel build exist; the cross-platform wheel matrix and installed-package matrix remain open.

M-6 decision (2026-12-17): Linux, macOS, and Windows wheels on x86_64 and
arm64 remain required. A missing native extension does not enable the former
pure-Python fallback; that wording is superseded by TASK-80 and the native-only
decision. This task remains open.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
