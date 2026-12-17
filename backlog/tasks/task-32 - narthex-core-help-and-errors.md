---
id: TASK-32
title: 'narthex-core: help and errors'
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - help
milestone: m-3
dependencies:
  - TASK-31
priority: medium
type: task
ordinal: 32000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Help text and error wording are compared byte for byte, so the Rust implementations have to follow the specs exactly.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Help output matches the Python goldens at 80 columns
- [ ] #2 Every failure kind maps to the same exit code and message
- [ ] #3 The JSON error object matches
- [ ] #4 No provider or host code is invoked to produce help or usage errors
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
