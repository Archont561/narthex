---
id: TASK-63
title: Add a golden and a feature per new surface
status: Done
created_date: '2026-12-10'
updated_date: '2026-12-17'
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
- [x] #1 `$defs` has a golden covering all five model families
- [x] #2 The OCS export has a golden covering a nested group
- [x] #3 Each client target has a golden and a scenario that runs it
- [x] #4 `python.goldens` is green and the census constant matches
<!-- AC:END -->

# Reconciliation

*2026-12-17: three of the four are true; the fourth waits on task 49.*

- **#1** — `tests/golden/defs/families.json` records one `$defs` table that reaches
  all five families at once (a dataclass `Receipt` holding a NamedTuple, an enum,
  two TypedDicts and a pydantic model). `TestTheTableIsTheGolden` compares it byte
  for byte and writes it only under `--update-goldens`, as the client goldens do.
  The feature half already existed: `core/schemas.feature` carries four scenarios.
- **#3** — was already true when this pass arrived: `tests/golden/clients/cafe.{py,ts,rs}`
  compare byte for byte, and `clients.feature` runs each target with its own recorded
  scenario golden.
- **#4** — `narthex:goldens` is green at 1328 (the new golden test among them) and
  `narthex-tools:goldens` at 178; the census constants are unchanged at 99 runtime,
  40 tools and 36 claims, because no new scenario records a run.
- **#2** — the OCS export is not in this repository; it is task 49, whose description
  already holds the spike's two findings. Its golden lands with it. Ticking this box
  before the export exists would record a surface no one can read.

*Closed 2026-12-17: task 49 landed, so #2 is true now.* The export's golden is
`tests/golden/opencli/store.json`, and it covers the nested group the box asks
for; the fourth box stayed ticked, and the census it names moved with the
scenarios 49 brought (44 tools goldens, 38 claims) rather than staying still.

- The two boundaries the description names now exist as `import_gate` rules:
  `boundary-schemas-do-no-io` (schemas.py never reaches for the outside world) and
  `boundary-clientgen-imports-no-app` (the document is the only input).
