---
id: TASK-31
title: 'narthex-core: tokenizer, binder, provenance'
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - rust
  - parser
milestone: m-3
dependencies:
  - TASK-30
priority: medium
type: task
ordinal: 31000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The parser is the most visible part of the CLI and the place where two implementations most easily diverge.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Tokenising and binding match the grammar spec and the stage fixtures
- [ ] #2 Provenance records argv, env or default for every parameter
- [ ] #3 Suggestions for unknown options match the Python implementation
- [ ] #4 Negative numbers and the -- terminator behave as specified
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
