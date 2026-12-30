---
id: TASK-33
title: 'narthex-core: renderers'
status: Done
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
- [x] #1 Table, JSON and plain output match the Python goldens
- [x] #2 Float, datetime and duration formatting match the canonical rules
- [x] #3 Display width matches the shared fixture
- [x] #4 JSON key order is model field order
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The Rust renderers and their golden/fixture tests are implemented under `crates/narthex-core/src/render/`.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
