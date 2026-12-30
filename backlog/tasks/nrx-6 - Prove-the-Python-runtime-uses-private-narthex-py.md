---
id: NRX-6
title: Prove the Python runtime uses private narthex-py
status: To Do
assignee: []
created_date: '2026-12-30T17:23:17Z'
labels:
  - rust
  - python
  - packaging
  - conformance
milestone: m-5
dependencies:
  - NRX-5
documentation:
  - backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: high
type: task
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Complete the engine cutover after NRX-5, using TASK-39, TASK-40, TASK-41, and TASK-71 as the related implementation work. Keep crates/narthex-py private with publish = false and deliver its native extension through the Python wheel. Prove that Python executes the Rust pipeline rather than merely importing the binding.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 crates/narthex-py remains publish = false, is not published to crates.io, and its native extension is built and loaded through maturin in the Python distributions.
- [ ] #2 App.run, narthex.testing.run, and the narthex-tools console entry points invoke narthex_native.run and the Rust narthex-core pipeline; an integration test proves that the Rust engine executes.
- [ ] #3 The Python Host call, provide, and ask crossings, async future draining, and Python exception to Failure mapping pass tests while the public Python API and golden tests remain green.
- [ ] #4 The temporary Python engine fallback and flag are removed, one engine runs the suite, and the final differential report and full test results are linked from milestone m-5.
<!-- AC:END -->
