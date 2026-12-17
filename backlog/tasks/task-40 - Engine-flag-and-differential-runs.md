---
id: TASK-40
title: Engine flag and differential runs
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - conformance
milestone: m-4
dependencies:
  - TASK-39
priority: low
type: task
ordinal: 40000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Both engines stay runnable during the transition, so that a divergence is caught immediately and the goldens arbitrate.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 NARTHEX_ENGINE=python|rust selects the engine
- [ ] #2 Every scenario runs through both engines with identical results
- [ ] #3 The pure-Python engine remains in the package as the oracle
- [ ] #4 Performance of the fast paths is measured and recorded
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
