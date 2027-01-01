---
id: TASK-98
title: Make the feature matrix a gate, and run the service groups
status: In Progress
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - conformance
  - testing
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: high
type: testing
ordinal: 76200
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The matrix describes parity; the harness does not enforce it. Two holes:

**The ledger is one-directional.** `conformance/known-differences.json` fails
the gate when a difference stops differing, and the invoice script cannot make
`conformance/invoices/known-differences.json` stale by passing. The feature
matrix has no such rule, so a row can say `python_host` long after the native
implementation landed, or name a scenario that no longer exists. decision-29
makes the row a claim, so a claim has to be checkable.

**The script never runs the service groups.** `conformance/invoices/script.json`
holds 6 scenarios and 46 steps over commands, arguments, options, dependencies,
hooks, errors, output, dry-run, secrets and refusals -- and not one step of
`shell`, `completion`, `config` or `agents`. "Zero application-level
differences" therefore means "zero among the commands the script chose to
exercise", which is why the five `python_host` rows could stay invisible: the
only three that are services are exactly the ones the script steps around.

The work is in two halves that belong together. First, give every `python_host`
row the discipline the difference ledger already has: a named owner, a task
that will close it, and a guard that fails when the task is Done and the row has
not moved. Second, extend the script so the service groups are executed on both
faces, which is what TASK-94, TASK-95 and TASK-96 will need in order to prove
anything.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every `python_host` row names the backlog task that will close it, and `tools/tests/test_feature_matrix.py` fails when that task is Done while the row is still `python_host`
- [x] #2 Every `scenario` and `suite` a row names resolves to something that exists, and the guard fails when one does not -- a row may not point at a scenario the harness has dropped
- [ ] #3 `conformance/invoices/script.json` gains steps for the service groups: `shell completion` for each supported shell, `shell` reading piped lines, `config path` with and without a config file, and an `agents mcp` exchange over stdio, each run on both faces
- [ ] #4 Each new step compares the channels the row claims -- exit code, records, stdout, stderr, trace and document -- and any difference is either closed or entered in `conformance/invoices/known-differences.json` with a reason
- [x] #5 The guards fail when the matrix is missing a row for a service group the app actually mounts, so a new service cannot arrive unclassified
- [x] #6 Both new rules are shown failing before they are shown passing: the change includes the mutation that trips each one, or a test that constructs it
<!-- AC:END -->

# Notes

The first half can land before TASK-94 to TASK-96 and should: it turns the
matrix into a to-do list that cannot quietly go stale, and it is the only part
of this milestone that holds the other three accountable.

The second half needs the implementations to compare against, so its steps will
start as entries in the invoice diff ledger and end as removals from it.

# Progress

**The matrix half is done** (criteria #1, #2, #5 and #6), in the order the
milestone needed it: the rules started failing on the rows they should.

- `conformance/feature-matrix.json` moves to schema 2 and gains a `closure` on
  every row that is not `shared`. The three service rows name the task that
  will move them (TASK-94, TASK-95, TASK-96); the two tool rows are permanent
  and say why -- there is no direct Rust `narthex` command by design, so
  entry-point parity is not a row that closes -- with a reference the guard
  resolves.
- `tools/src/narthex_repo/feature_matrix.py` holds the rules so a test can hand
  them a mutated copy: a closure whose task is `Done` while the row is still
  `python_host`, a task that no longer exists, a permanent closure with no
  reason or a reference that does not resolve, a scenario or suite the harness
  no longer runs, and a service group the packages mount without a row.
- `tools/tests/test_feature_matrix.py` keeps its four original contracts and
  adds eight, four of them mutations: each rule is shown failing before the
  clean tree is shown passing.

What remains is the second half: #3 and #4 need the service groups to run on
both faces, which is TASK-94, TASK-95 and TASK-96. Until then the script steps
would only record differences in the invoice ledger, which is what this task
exists to stop doing by accident.
