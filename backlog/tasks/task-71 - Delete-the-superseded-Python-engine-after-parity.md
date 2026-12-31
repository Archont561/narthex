---
id: TASK-71
title: Delete the superseded Python engine after parity
status: To Do
assignee: []
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
labels:
  - python
  - rust
  - migration
milestone: m-4
dependencies:
  - TASK-37
  - TASK-40
documentation:
  - backlog/docs/doc-31 - Deduplication-moving-the-logic-to-the-Rust-core.md
priority: medium
type: migration
ordinal: 71000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The parity window ends with deletion, not coexistence (doc-31, section 1).
Once TASK-37's differential runs are byte-green across the suite with the Rust
engine and TASK-40's flag has carried both engines through a full cycle, the
Python counterparts of the proven stages are removed: `runtime/argv/`, the
invocation loop in `runtime/engine.py`, the graph structure in
`runtime/depends.py`, and help plus the simple renderers. What stays Python is
what decision-28 assigns it -- the reflector, I/O, the Rich-layout renderers
and the service bodies. The engine flag and its fallback go with the deletions:
two engines never become the way it is.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 every stage proven byte-exact has its Python counterpart deleted -- argv parsing, the invocation pipeline, the DI graph structure, help and TSV/plain renderers -- and the suite stays green after each deletion
- [ ] #2 `NARTHEX_ENGINE` and the Python fallback path are removed; one engine runs the suite
- [ ] #3 decision-27's reflector files and the services (settings, shell, templating, agents) remain Python -- deletion stops at the seam named in doc-31 section 2
- [ ] #4 the final differential report (both engines, byte-identical, full suite) is recorded as the evidence the deletions were safe

M-6 decision (2026-12-17): the native-only decision confirms that no
missing-extension Python fallback may be introduced. TASK-71 remains open;
this note does not mark any deletion or acceptance criterion complete.
<!-- AC:END -->
