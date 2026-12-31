---
id: TASK-37
title: Parity harness and mismatch fixes
status: Done
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-22T00:00:00Z'
labels:
  - rust
  - conformance
milestone: m-3
dependencies:
  - TASK-36
priority: medium
type: task
ordinal: 37000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The point of the Rust core is that it behaves exactly like the Python reference, which has to be demonstrated rather than assumed.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The harness runs every scenario through both implementations and diffs stdout, stderr, exit code and manifest
- [x] #2 All scenarios are byte-identical
- [x] #3 The parity report is reproducible in CI
- [x] #4 Remaining differences are recorded with a reason
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
Reconciled 2026-12-22 against the tree, criterion by criterion; the Rust parity harness is implemented.

| AC | State | Evidence |
|---|---|---|
| #1 runs every scenario through both implementations, diffing stdout, stderr, exit code and manifest | **yes** | `narthex_repo.parity` runs the 21 pipeline cases through Python's `engine.drive` at this commit and through `examples/conformance/src/bin/parity.rs` (`run_with`); the exit code, the records, both streams, the trace and the document are compared per case -- six channels, nameable one by one |
| #2 all scenarios byte-identical | **yes** | 21/21 cases, 6/6 channels, in the gate's `parity-check` leg |
| #3 the report is reproducible in CI | **yes** | `crossgrain run parity-check` sits in `check-deps` after `rust-test`; the report is one digest per channel per case with no timestamps, durations or absolute paths, and lands under `target/`, which the gitignore already covers |
| #4 remaining differences are recorded with a reason | **yes** | `conformance/known-differences.json`; an entry no case needed fails the leg, so the file cannot outlive the difference it excuses |

**Scope, stated rather than implied.** The suite is the pipeline suite: the
scenarios both implementations implement today. What the Python engine still
owns alone -- the Rich layouts, prompt drawing, the settings/shell/templating/
agents services -- is not silently passed; it is outside this harness until its
port lands (TASK-39, TASK-40), which is why TASK-71's deletions wait on this
leg staying green.

**Not a fixture replay.** TASK-35 judged the Rust facade against the answers
recorded in the suite; this judges it against Python's answers taken now, so a
change to the reference that nobody regenerated fails here instead of being
blessed by the record.

**Two fixes found on the way, both recorded in the pull request:** the gate's
link check was red on `doc-8` because `napi.rs` answers a 301 pointing at
itself (excluded in `lychee.toml` until upstream answers), and the committed
`Cargo.lock` had drifted from a crates.io index that moved after it was
written (refreshed through the `cargo-lock` workflow, the only permitted way).

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
