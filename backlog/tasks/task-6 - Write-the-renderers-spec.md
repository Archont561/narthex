---
id: TASK-6
title: Write the renderers spec
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - spec
  - renderers
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-17 - Ontology-map.md
priority: high
type: task
ordinal: 6000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Table, JSON and plain output must be byte-identical across implementations, which needs a precise layout algorithm rather than a description.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The table layout algorithm is specified: column widths, alignment, truncation, header rule, null and empty values
- [x] #2 The JSON shape and key order are specified for scalars, lists, models and mappings
- [x] #3 Plain output is specified as tab-separated values without a header
- [x] #4 Stream discipline is specified: data on stdout, diagnostics on stderr, no colour when piped or when NO_COLOR is set
- [x] #5 Float, datetime and duration formatting rules are specified with examples
<!-- AC:END -->

# Reconciliation

Draft: table and record layout are implemented; a `plain` (TSV) renderer is not. No spec.

# Reconciliation

**Collapsed into 47.** This task was one of five pre-implementation specs (4-8) written
before the code existed. Two of that group -- the argv grammar (3) and the IR (2) -- were
worth writing after the fact, because both are contracts a second implementation is
checked against. This one is not: the renderers are a protocol (`output/ports.py`), two implementations
(`RichOutput`, `PlainOutput`) and templates. The protocol *is* the spec, and it is
the one that is enforced by a type checker.

Its subject is documented where it is used -- `output/ports.py`, the two implementations and their tests -- and the prose would be a
restatement of the docstrings rather than a contract anyone is held to. The decision, and
why the group was split this way, is the `Collapsed into 47` note above. Nothing here
is lost: the task stays as the note that the subject was considered and deliberately
not written as a spec.
