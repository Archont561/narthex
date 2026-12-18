---
id: TASK-33
title: 'narthex-core: renderers'
status: To Do
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - rust
  - renderers
milestone: m-3
dependencies:
  - TASK-31
priority: medium
type: task
ordinal: 33000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Renderers must produce identical bytes, which makes float formatting, display width and key order the hard parts.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Table, JSON and plain output match the Python goldens
- [ ] #2 Float, datetime and duration formatting match the canonical rules
- [ ] #3 Display width matches the shared fixture
- [ ] #4 JSON key order is model field order
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
