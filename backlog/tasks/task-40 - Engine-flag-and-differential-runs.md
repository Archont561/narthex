---
id: TASK-40
title: Engine flag and differential runs
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-18T00:00:00Z'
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

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The differential harness exists; the NARTHEX_ENGINE selector and the remaining acceptance criteria are still open.

M-6 decision (2026-12-17): the 0.2.0 runtime is native-only and has no
missing-extension Python fallback. The selector/fallback wording above is
stale and must be reconciled with TASK-80 and TASK-71; this task is not marked
complete by that decision.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
