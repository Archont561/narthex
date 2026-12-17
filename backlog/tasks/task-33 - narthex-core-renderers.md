---
id: TASK-33
title: 'narthex-core: renderers'
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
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

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
