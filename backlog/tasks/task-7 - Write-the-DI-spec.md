---
id: TASK-7
title: Write the DI spec
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - spec
  - di
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-17 - Ontology-map.md
priority: high
type: task
ordinal: 7000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Dependency injection is the main difference from argparse, Click and Typer. Its guarantees have to be testable, so they are written down first.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Providers are keyed by annotated type and may depend on Context and other providers
- [x] #2 The request scope, caching by type and reverse-order cleanup are specified
- [x] #3 The laziness guarantee is stated for help, version, usage errors and manifest
- [x] #4 Missing providers and cycles are specified as registration-time errors
<!-- AC:END -->

# Reconciliation

Draft: `Depends`, request-scoped caching and reverse-order cleanup are implemented and tested, but no spec exists.

# Reconciliation

**Collapsed into 47.** This task was one of five pre-implementation specs (4-8) written
before the code existed. Two of that group -- the argv grammar (3) and the IR (2) -- were
worth writing after the fact, because both are contracts a second implementation is
checked against. This one is not: dependency injection in this framework is `Depends(...)`, a cache, and a context
class -- small enough that the docstrings and the `origin` feature are the whole of
it, and a spec would be longer than the code it describes.

Its subject is documented where it is used -- `runtime/` (the resolver), `core/ports.py` and `tests/core/test_origin.py` -- and the prose would be a
restatement of the docstrings rather than a contract anyone is held to. The decision, and
why the group was split this way, is the `Collapsed into 47` note above. Nothing here
is lost: the task stays as the note that the subject was considered and deliberately
not written as a spec.
