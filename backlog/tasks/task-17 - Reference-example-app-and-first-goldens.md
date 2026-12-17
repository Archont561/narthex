---
id: TASK-17
title: Reference example app and first goldens
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - example
  - conformance
milestone: m-1
dependencies:
  - TASK-11
  - TASK-12
  - TASK-13
  - TASK-14
  - TASK-15
  - TASK-16
priority: high
type: task
ordinal: 17000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A small reference app exercises every walking-skeleton feature and gives the suite something to run against. Its goldens are the first contract.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The app has three commands using options, positionals, a provider and a renderer
- [x] #2 All scenarios for the walking skeleton are green
- [x] #3 Goldens have been read once and accepted
- [x] #4 The app runs from a console script
<!-- AC:END -->

# Reconciliation

*Closed 2026-12-03: superseded in fact, not only in scope.* The earlier note said "there
is no reference example app and no golden set for its output. Superseded in scope by
task-25" -- and then task 25 did it:

| AC | Where |
|---|---|
| #1 three commands with options, positionals, a provider, a renderer | `examples/invoices` has **eight**: new, list, show, send, pay, total, report, whoami |
| #2 walking-skeleton scenarios green | the full scenario set is green (1382 tests) |
| #3 goldens read and accepted | 104 scenario goldens, `pytest --goldens` (task 29) |
| #4 runs from a console script | `[project.scripts] invoice = "invoice.cli:main"` |

It asked for three commands and got eight, so it did not merely satisfy its own
criteria -- it made them the smaller version of a larger example. Nothing in it remains
to do, and keeping it open would have double-counted task 25's work.
