---
id: TASK-63
title: Add a golden and a feature per new surface
status: To Do
created_date: '2026-12-10'
labels:
  - testing
milestone: m-0
dependencies:
  - TASK-61
priority: high
type: testing
ordinal: 3000
---

# Description

The repository's rule is that a generated artifact has a recorded answer and a behaviour
has a Gherkin scenario. The surfaces this round produced have neither yet: the manifest's
`$defs`, the OpenCLI export, and the three client targets.

Each one needs, before it is trusted:

- a golden under `tests/`, updated only with `--update-goldens`
- one `.feature` file, 3-4 scenarios
- an `.alint` rule where a boundary is involved (`core/schema.py` does no I/O; the
  clients module imports no app)

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `$defs` has a golden covering all five model families
- [ ] #2 The OCS export has a golden covering a nested group
- [ ] #3 Each client target has a golden and a scenario that runs it
- [ ] #4 `python.goldens` is green and the census constant matches
<!-- AC:END -->
