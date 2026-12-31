---
id: NRX-10
title: Reconcile native toolkit ownership and parity evidence
status: To Do
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - rust
  - python
  - conformance
milestone: m-6
dependencies: []
documentation:
  - backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md
  - backlog/milestones/m-6 - m6-release-readiness.md
priority: medium
type: task
ordinal: 10000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The feature matrix and m-5/NRX parity claims still describe project
scaffolding and client generation as Python-owned and say the generator is not
reimplemented in Rust. Native implementations now exist under
`crates/narthex-tools/src/services/scaffold.rs` and `clients.rs`, with CLI
coverage. The Python distribution still owns the direct `narthex` console
script, while the Rust crate owns `cargo-narthex`; the matrix must distinguish
those entry points rather than claiming that an implementation is not connected
or silently dropping the native toolkit.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Update the feature matrix to distinguish the Python console, Rust `cargo-narthex`, and native scaffolding/client generation.
- [ ] #2 Add executable toolkit/client parity coverage or explicitly record Python-host ownership and untested surfaces; do not infer toolkit parity from runtime reports alone.
- [ ] #3 Reconcile m-5 and NRX-4/NRX-5/NRX-6 claims and replace or qualify stale ignored `target/` evidence with current results.
<!-- AC:END -->

# Reconciliation

The historical consolidated report is 68/68 (22 pipeline plus 46 invoice
cases), but its pipeline document channel includes the `source-locations`
normalization. The invoice report has no recorded differences or unexercised
entries. Neither report demonstrates native toolkit/client parity by itself.
