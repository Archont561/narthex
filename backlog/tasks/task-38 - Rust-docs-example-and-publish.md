---
id: TASK-38
title: Rust docs, example and publish
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-27T00:00:00Z'
labels:
  - rust
  - docs
  - packaging
milestone: m-3
dependencies:
  - TASK-37
priority: medium
type: docs
ordinal: 38000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust workspace is a deliverable in its own right: it needs docs, an example, and -- for the library crates -- publication. The Python distribution ships wheels (task-41); crates.io serves Rust consumers.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 narthex-core, narthex-macros and narthex are published to crates.io; narthex-py ships as wheels, not as a crate
- [ ] #2 A Rust example app passes the unmodified suite
- [ ] #3 The crate docs cover the builder, the macros and the Host trait
- [ ] #4 The README shows the same command as the Python README
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
No Rust code exists yet. The description and criteria above are rewritten for
the PyO3 shape.

# Notes

The publish half of #1 is wired and waiting on its first tagged release: the
`crates` job in `release.yml` publishes `narthex-core`, `narthex-macros` and
`narthex` over trusted publishing, and `workflow_tasks crates-publish` holds
the order, the tag/version check, the index-lag retry and the skip-if-present
rule (PR #74, doc-30 section 2.1). Nothing is on the registry yet, so #1 stays
open until a `v*` tag whose version matches the workspace publishes all three.
The crates also carry no `description` or `README.md`, which their crates.io
pages need before they are worth visiting -- that lands with #3. #2 and #4
remain untouched.

# Dropped

Dropped: narthex is Python only; see decision-27. Superseded by decision-28 (2026-12-18).
