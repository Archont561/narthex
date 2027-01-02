---
id: TASK-101
title: Run the service groups through all six channels
status: To Do
assignee: []
created_date: '2027-01-02T00:00:00Z'
updated_date: '2027-01-02T00:00:00Z'
labels:
  - conformance
  - testing
milestone: m-8
dependencies:
  - TASK-94
  - TASK-95
  - TASK-96
  - TASK-98
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: medium
type: testing
ordinal: 76500
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`conformance/invoices/script.json` runs the three service groups on both faces
(TASK-98) and compares what a run leaves: the exit code, the two streams and the
ledger. Those are four of the six channels the parity harness owns
(`tools/src/narthex_repo/parity/_common.py`): the two it does not compare between
entry points are the **document** the declarations built and the **trace** of
what crossed the host while they ran.

Both are measured inside the pipeline suite, which drives the two *engines* over
one Python declaration. Neither is measured between the two *entry points* -- a
Python app and a Rust binary -- because a binary has no way to answer with the
document it built, and the invoice harness has no place to read a trace from.
That is the whole of what keeps the three `python_host` rows where they are:
their `host_spi` says the group is answered by the host rather than by Python,
and the surface is therefore claimed as a loan against a measurement the harness
cannot make yet.

This task makes the two channels observable across entry points and moves the
rows on what the measurement says.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Both faces can answer with the document they built -- one step, one rendering, the same keys -- and the harness compares it as the `document` channel
- [ ] #2 Both faces record what crossed the host during a step, and the harness compares it as the `trace` channel
- [ ] #3 `CHANNELS` in `tools/src/narthex_repo/invoices_parity.py` is the parity harness's six, the report names all six, and every service step compares them
- [ ] #4 `service.shell-completion`, `service.settings` and `service.agents-mcp` move to `shared`, or the row says precisely which channel does not agree and names the task that closes it
- [ ] #5 The guards stay green: a difference that stops differing still fails, the matrix rules still hold, and the `unexercised` list still means what it says
- [ ] #6 Each new rule is shown failing before it is shown passing -- the change includes the mutation that trips it, or a test that constructs it
<!-- AC:END -->

# Notes

The document channel is not a new idea in this repository: `conformance/known-differences.json` already carries a `document` channel and the ledger entry that governs it (`source-locations`). Both faces record declaration provenance since TASK-97, so the comparison needs the same rule the pipeline suite uses -- what a declaration says, not the file and line it says it at.

The trace is the harder half. It must be the same crossing on both faces: the providers resolved, the bodies called and the sinks written, in the order the engine handed them out. A recording sink the harness installs is one shape; an opt-in variable the server and the command line both honour is another. What it must not be is a second implementation of the pipeline's bookkeeping, because a trace that is computed rather than observed proves nothing.

The rows' `host_spi` text is the record of what each surface is claimed to be, so it moves with the measurement rather than before it.
