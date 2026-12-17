---
id: TASK-49
title: Export the manifest as an OpenCLI Specification document
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - feature
milestone: m-2
dependencies:
  - TASK-48
documentation:
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: low
type: feature
ordinal: 49000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The OpenCLI Specification (OCS, `opencli.org`) is the closest thing to OpenAPI for a
command line: `opencli` version, `info`, and one root `command` with nested `commands`,
`options`, `arguments` and `exitCodes`. Its stated uses include "generate clients for
interacting with CLI tools" and "automate external tools such as MCP servers".

A projection is ~170 lines: read the tree `serialize.tree(app)` already builds and emit
the OCS shape. Nothing about the IR changes. The OCS has no type field, so `int`, `bool`
and `float` survive only in `metadata`, which the spec added for extension.

A working spike exists outside the repository: a flat app and a nested-group app both
validate against the upstream JSON Schema.

Two findings from the spike worth keeping:

- A mounted `CommandGroup` appears under the IR's `apps`, not `commands`. Missing that
  drops an entire sub-tree and the document still validates.
- `arity.maximum: null` is rejected by the published schema even though the prose says
  an absent maximum means unlimited. The key has to be omitted.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `narthex manifest --format opencli` emits a document that validates against the upstream schema
- [x] #2 The default format is unchanged; `--check` stays narthex-only
- [x] #3 A golden pins the output for the reference app, including a nested group
- [x] #4 The OCS version and schema URL are pinned, because upstream self-describes as a proposal
<!-- AC:END -->

# Reconciliation

*2026-12-17: all four, checked against the published schema.*

- **#1** — `narthex manifest --format opencli` writes the document, and the test
  validates it against the schema vendored from `spectreconsole/open-cli`, the
  repository behind opencli.org, so validation never needs the network.
- **#2** — the default output is the IR, byte for byte as before, and
  `--check --format opencli` is refused with exit 2: the check compares the
  narthex manifest only. An unknown format is refused with the ones there are.
- **#3** — `tests/golden/opencli/store.json` pins the store app: a mounted
  `billing` group under the root, a positional, a flag with a default, and a
  flag with choices. The nested group was the spike's finding -- it lives in
  the IR's `apps`, and reading only `commands` drops it while the document
  still validates.
- **#4** — `OPENCLI = "0.1"` and the schema URL are constants in
  `services/opencli.py`, emitted as the document's `opencli` and `$schema`
  fields and asserted by the tests, so an upstream change is an edit to two
  lines rather than a surprise inside a golden diff.
- Also in this round: `features/cli/manifest.feature` with four scenarios, the
  `boundary-opencli-imports-no-app` import gate (the strictest of the three:
  the projection imports nothing of narthex at all), and the census recount the
  new scenarios brought -- 44 tools goldens, 38 claims.
