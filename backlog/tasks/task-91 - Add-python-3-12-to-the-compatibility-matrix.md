---
id: TASK-91
title: Add Python 3.12 to the compatibility matrix
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - ci
  - python
  - testing
milestone: m-7
dependencies: []
documentation:
  - backlog/milestones/m-6 - m6-release-readiness.md
  - backlog/docs/doc-3 - Roadmap.md
priority: low
type: chore
ordinal: 75500
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The compatibility matrix in `.github/workflows/validate.yml` runs the Python
compatibility suite on 3.11, 3.13, 3.14, and 3.15, but omits 3.12. Both
distributions declare `requires-python = ">=3.11"`, so 3.12 is a supported
interpreter that no CI job exercises. M6 decided the supported Python range is
3.11 through 3.15, which makes the 3.12 gap inconsistent with the stated
range: a change that passes on the surrounding versions can still fail on the
one interpreter that is declared supported but never run.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add Python 3.12 to the matrix in `.github/workflows/validate.yml` with
  the same environment and compatibility-suite steps as the other entries.
- [ ] #2 Confirm the 3.12 job runs the native-extension build and the
  compatibility suite to completion, so the entry is real coverage rather than
  a declared one.
- [ ] #3 If 3.12 is intentionally excluded, record the reason next to the
  matrix so the omission is a decision rather than drift.
<!-- AC:END -->

# Reconciliation

Not started. This is a small, mechanical coverage change. The environment name
and pixi environment for the 3.12 entry must match the pattern the existing
entries use, and the job should be verified once so the added entry is evidence
rather than an aspiration. If the matrix intentionally samples odd/even
interpreters, that rationale belongs in the workflow comment and this task's
reconciliation, not left implicit.
