---
id: TASK-32
title: 'narthex-core: help and errors'
status: Done
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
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
- [x] #1 Help output matches the Python goldens at 80 columns
- [x] #2 Every failure kind maps to the same exit code and message
- [x] #3 The JSON error object matches
- [x] #4 No provider or host code is invoked to produce help or usage errors
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.

Delivered by `crates/narthex-core/src/help/` and `.../failures/`: the
context, the template's rows and the output port's wrap for help; the
taxonomy's statuses, JSON body and text-report nodes for failures. The
fixtures under `crates/narthex-core/tests/fixtures/{help,errors}/` are the
Python reference's own answers, regenerated from `help_fixtures.py` by the
freshness test, and `tests/help.rs` compares byte for byte -- including the
goldens' 80-column layout (also pinned at 40 and 1000). The modules depend
on the IR and argv stages alone, so no provider, host or terminal is
reached to produce either answer.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
