---
id: TASK-30
title: 'narthex-core: IR types, type system, validation'
status: To Do
assignee: []
created_date: '2026-12-03T22:58:50Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - rust
  - core
milestone: m-3
dependencies:
  - TASK-17
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 30000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust core starts with the parts that depend only on the IR: the types, the type system and validation. They can be checked with stage fixtures before any host code exists.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The IR types serialise to and from JSON identically to the Python implementation
- [x] #2 Every v0 type parses, validates and formats according to the spec
- [x] #3 The Rust stage runner passes the type fixtures
- [ ] #4 Unknown fields and invalid IR are rejected with the same messages as the schema validator
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.

*Implemented 2026-12-18: the IR reads and writes the Python writer's bytes.*
Criteria #1–#3 have fixture evidence. Criterion #4 remains open: the Rust reader's
unknown/missing-key messages follow the documented JSON-path contract, while only
the version messages are byte-matched to Python; they are not claimed to match a
Python schema validator byte for byte.

| AC | Where |
|----|-------|
| #1 byte-identical serialisation | `crates/narthex-core/src/ir/model.rs` (`to_value`/`to_manifest`) against `tests/fixtures/documents/*.json`; five documents round-trip byte for byte in `tests/stage.rs` |
| #2 every v0 type | `src/ir/types.rs` with `tests/fixtures/types/v0.json` — 19 spellings parse, validate and format back, 7 are refused at parse |
| #3 the stage runner | `crates/narthex-core/tests/stage.rs` — three families: documents, refusals, types |
| #4 the same messages | **open:** version messages byte-match `serialize.py::version()` (5 refusal oracles); unknown and missing keys follow doc-19 §6's JSON-path contract, but are not byte-matched to a Python schema validator |

The fixtures are generated from the Python writer (`tests/fixtures/ir_documents.py`)
and committed; `tools/tests/test_ir_fixtures.py` regenerates them and fails on any
drift, so the fixtures are checked against the code they describe rather than merely
kept.

Doc drifts recorded against the code — the generated fixtures are the ground truth:

- §3's input table omits `variadic`; the input object has 14 keys including it.
- §4's dependency example shows `cache`/`context`; the code writes `use_cache` only.
- §4's settings example is `{kind, type, params}`; the code writes
  `{kind, name, format, fields}` with each field `{kind, name, type, default,
  secret, help}`.
- §7 says "No `ir` key means version 1"; `serialize.py::version()` refuses a
  missing marker. Rust follows the code: `missing IR version; expected 1`.

Two open calls resolved while implementing:

- **§6 messages are Rust-first.** The reader writes the JSON-path messages
  (`unknown key 'x' at commands[0].command.params[0]`); `serialize.py` is
  unchanged — Python has no reader to speak them. AC#4 therefore splits: the
  version messages are byte-matched to Python, the unknown-field messages are
  recorded spec-first against doc-19 §6.
- **The stage-fixture format was written inside this task**, not in task-8:
  `tests/fixtures/{documents,refusals,types}` plus the generator and runner
  above. The trigger task-8 left for task-47 has fired; noted there.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
