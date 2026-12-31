---
id: TASK-83
title: Reconcile the strict IR reader contract
status: Done
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - ir
  - conformance
milestone: m-6
dependencies: []
documentation:
  - backlog/docs/doc-19 - The-IR-version-1.md
  - backlog/milestones/m-6 - m6-release-readiness.md
priority: high
type: task
ordinal: 9000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`backlog/docs/doc-19 - The-IR-version-1.md` says that reading is strict,
unknown keys are errors, and errors carry JSON paths. The Python
`serialize.walk` implementation checks only the root version and explicitly
leaves judgment to the linter; the tools walker has the same version-only
boundary. The Rust reader is strict. A read-only probe with an unknown root
key returned an empty walk, while a missing `ir` key raised `NarthexError`.
The specification and implementations therefore need an explicit contract
decision before IR consumers can rely on either behavior.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [x] #1 Decide and document whether `serialize.walk` is version-only or strict, and align doc-19, the Python readers, and the Rust reader with that decision.
- [x] #2 If strict reading is required, reject unknown keys with JSON-path errors and add cross-language fixtures; otherwise revise doc-19 and identify the linter boundary explicitly.
- [x] #3 Reconcile stale IR shape/version wording and add regression tests for missing versions and unknown keys.
<!-- AC:END -->

# Reconciliation

This is a contract reconciliation, not an assumption that every malformed IR
mapping must be rejected by the lightweight walker. The chosen boundary must
be consistent for Python and Rust consumers.

Decision (2026-12-17): Python `walk()` and `walk_unchecked()` are lightweight,
version-checked traversal helpers. Strict schema validation is provided by the
native IR reader and the explicitly strict Python `validate_document` validator;
linter projections are not validators. Regressions cover unknown keys and
missing version markers on both Python walkers, while the refusal fixtures compare
the two strict readers' messages.
