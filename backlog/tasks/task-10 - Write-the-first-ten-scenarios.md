---
id: TASK-10
title: Write the first ten scenarios
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - conformance
milestone: m-0
dependencies:
  - TASK-9
  - TASK-3
  - TASK-4
  - TASK-5
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: high
type: task
ordinal: 10000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The first scenarios cover grammar, help and errors, which are the areas where two implementations are most likely to disagree.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Ten scenarios cover long and short options, bundling, =, --, negation, repetition and arity
- [x] #2 Help output is covered at root, group and command level
- [x] #3 Usage and validation errors are covered with their exit codes
- [x] #4 Every golden has been read once and accepted
<!-- AC:END -->

# Reconciliation

19 feature files carry the scenarios, well past the first ten.
