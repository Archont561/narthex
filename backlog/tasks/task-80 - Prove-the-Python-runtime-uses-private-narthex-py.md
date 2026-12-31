---
id: TASK-80
title: Prove the Python runtime uses private narthex-py
status: Done
assignee: []
created_date: '2026-12-30T17:23:17Z'
labels:
  - rust
  - python
  - packaging
  - conformance
milestone: m-5
dependencies:
  - TASK-79
documentation:
  - backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: high
type: task
ordinal: 6000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Complete the engine cutover after TASK-79, using TASK-39, TASK-40, TASK-41, and TASK-71 as the related implementation work. Keep crates/narthex-py private with publish = false and deliver its native extension through the Python wheel. Prove that Python executes the Rust pipeline rather than merely importing the binding.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 crates/narthex-py remains publish = false, is not published to crates.io, and its native extension is built and loaded through maturin in the Python distributions.
- [x] #2 App.run, narthex.testing.run, and the narthex-tools console entry points invoke narthex_native.run and the Rust narthex-core pipeline; an integration test proves that the Rust engine executes.
- [x] #3 The Python Host call, provide, and ask crossings, async future draining, and Python exception to Failure mapping pass tests while the public Python API and golden tests remain green.
- [x] #4 The temporary Python engine fallback and flag are removed, one engine runs the suite, and the final differential report and full test results are linked from milestone m-5.
<!-- AC:END -->

## Reconciliation

`crates/narthex-py/Cargo.toml` remains `publish = false`; maturin builds the
abi3 extension into the runtime wheel, and the staged sdist rebuilds it from
the private crate sources. The wheel and sdist smoke tests install both
runtime/tools distributions, import `narthex_native` from the clean venv, run
an `App.invoke` command, and execute the invoice list renderer. Public
`App.run`, `narthex.testing.run`, and the tools console entry have native
dispatch regressions. Host call/provide/ask, async caller-loop draining,
exception mapping, and renderer result provenance are covered by
`packages/narthex/tests/test_native.py`. The wheel/sdist smoke description above
is historical 0.1.0 evidence, not current 0.2.0 sign-off.

There is no `NARTHEX_ENGINE` selector in the runtime/tools source and no Python
fallback on the public App/testing/console paths; historical backlog references
to the removed flag are documentation only. `runtime.engine` remains
only as the differential oracle required by TASK-79 and as the Python-owned
service implementation where decision-28 assigns it; the new regression
`test_public_entries_do_not_fall_back_to_the_python_engine` pins the public
boundary. The historical consolidated differential report is
`target/parity/final-report.json` (68/68 identical); it is not current toolkit
or release evidence. Milestone m-5 qualifies the historical runtime, tools,
repository, and Rust workspace logs. The offline wheel/sdist artifacts and logs
under `target/release-candidate-offline/` and
`target/release-smoke-offline-current.log` are historical 0.1.0 evidence, not
current 0.2.0 sign-off.
