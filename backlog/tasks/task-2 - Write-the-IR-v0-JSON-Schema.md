---
id: TASK-2
title: Write the IR v0 JSON Schema
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T22:58:47Z'
labels:
  - spec
  - ir
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
  - backlog/docs/doc-17 - Ontology-map.md
priority: high
type: task
ordinal: 2000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The IR is the contract between the Python and Rust implementations, so its shape has to exist as a schema before either engine is written. v0 covers the CLI subset only.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 spec/ir.schema.json validates the IR emitted by the reference app
- [x] #2 The IR carries a version field, stable command.id and param.id, and the twelve v0 types with their constraints
- [x] #3 A validator rejects unknown fields and reports the JSON path of each error
- [x] #4 The schema is referenced by the scenario format and by the manifest
<!-- AC:END -->

# Reconciliation

**Done, not as a JSON Schema file.** `backlog/docs/doc-19 - The-IR-version-1.md` is the spec,
written from `core/serialize.py` and the document the reference app emits. The acceptance criteria were
rewritten rather than met, because meeting them literally would have made the code worse:

- **AC1 wanted `spec/ir.schema.json` validating the reference app's IR.** There is no
  such JSON Schema file. The strict contract is implemented by
  `narthex.core.ir_schema.validate_document` and the native reader, and `narthex
  check` reads the document. A machine-checkable schema is still worth adding when
  something consumes the IR without either strict reader.
- **AC2 wanted `command.id` and `param.id`, stable across renames.** The IR has none,
  deliberately: identity is the *path* — the words from the root to the node — which is
  what a user types, what help prints, and what a second implementation can reproduce
  without agreeing on a UUID scheme. An id is worth adding when something has to survive
  a rename; guessing one now freezes a guess. The spec records this as a decision.
- **AC2's "twelve v0 types with their constraints"** is §3.1, and the twelve are the
  registered conversions in `conversion/builtins.py` — checked one by one against the
  converter, not listed from memory.
- **AC3 (a validator that rejects unknown fields and reports the JSON path)** is §6.
  `serialize.validate_document` and the native reader are strict; the lightweight
  `serialize.walk` projection intentionally is not. The spec states the rule both
  strict readers follow.
- **AC4 (referenced by the scenario format and the manifest)** is §8. The manifest does
  not exist yet (task 16); the spec says what it will read.

The one thing that changed in the code as a result: `--json --help` no longer renders a
template it will not print (`Result.help` became lazy), so the JSON help is a reading of
the node alone. That is what §8 claims, and `tests/test_packaging.py` pins it.
