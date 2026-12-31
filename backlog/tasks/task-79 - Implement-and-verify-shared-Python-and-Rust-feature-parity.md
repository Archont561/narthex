---
id: TASK-79
title: Implement and verify shared Python and Rust feature parity
status: Done
assignee: []
created_date: '2026-12-30T17:23:12Z'
labels:
  - rust
  - python
  - conformance
milestone: m-5
dependencies:
  - TASK-78
documentation:
  - backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: high
type: feature
ordinal: 5000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Close the gaps identified by TASK-78 across the runtime and developer tools. Port portable shared behavior to Rust while preserving decision-28 ownership of Python reflection and I/O. Reuse the existing TASK-37, TASK-72, TASK-73, and TASK-74 evidence where applicable and add the missing coverage rather than duplicating it.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every shared matrix row from TASK-78 has an implementation and executable test in both Python and Rust; no shared row remains planned, unimplemented, or untested.
- [x] #2 The same conformance scenarios run through both implementations and match exit codes, records, stdout, stderr, and IR or manifest output; any intentional language-specific difference has an explicit owner and decision reference.
- [x] #3 The full Python and Rust test suites and the differential gate pass, and their reports are linked from milestone m-5.
<!-- AC:END -->

## Reconciliation

The pipeline differential now carries 22 cases, including a real dry-run plan
case, and compares all six channels (`exit_code`, `records`, `stdout`,
`stderr`, `trace`, and `document`). The report is `target/parity/report.json`;
the invoice application differential is `target/invoices/report.json`. The
native PyO3 differential tests exercise the same public runtime scenarios,
including async providers, generator unwinding, renderers, settings, and
public entry points. Full Rust workspace and Python package/tools gates are
recorded in milestone m-5. The five `python_host` matrix rows are not shared
runtime Host rows. Settings, shell, and agents remain Python-owned; the
scaffolding and client rows additionally record native `cargo-narthex`
implementations and do not claim cross-entry-point parity. The MCP transport
remains on the Python `run_command` service. Historical `target/` reports are
not current toolkit or release evidence.
