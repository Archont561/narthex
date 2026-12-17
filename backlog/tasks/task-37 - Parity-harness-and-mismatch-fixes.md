---
id: TASK-37
title: Parity harness and mismatch fixes
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - conformance
milestone: m-3
dependencies:
  - TASK-36
priority: medium
type: task
ordinal: 37000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The point of the Rust core is that it behaves exactly like the Python reference, which has to be demonstrated rather than assumed.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The harness runs every scenario through both implementations and diffs stdout, stderr, exit code and manifest
- [ ] #2 All scenarios are byte-identical
- [ ] #3 The parity report is reproducible in CI
- [ ] #4 Remaining differences are recorded with a reason
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
