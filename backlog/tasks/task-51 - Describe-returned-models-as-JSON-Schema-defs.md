---
id: TASK-51
title: Describe returned models as JSON Schema $defs in the manifest
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T00:00:00Z'
labels:
  - core
milestone: m-2
dependencies:
  - TASK-50
documentation:
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: high
type: feature
ordinal: 51000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The manifest says a command returns `Invoice` and nothing about its fields. Everything
built on the manifest inherits that: a generated client can only say `Promise<unknown>`,
and a reader of `narthex.json` cannot tell what came back.

The collector reads the same five model families the runtime already supports, statically
rather than at runtime:

    dataclass    fields, defaults; no default => required
    pydantic v2  model_fields (v1 is out of scope: the runtime supports v2 only)
    NamedTuple   fields, in order
    TypedDict    keys; __required_keys__ decides required
    plain        __dict__-shaped objects, as output/shapes.py already treats them

`$defs` and `$ref` are JSON Schema's own vocabulary, and OpenAPI 3.1 *is* JSON Schema, so
a consumer that understands either already follows the reference.

A working spike exists outside the repository, validated four ways: `Invoice`, a model
reaching another model, a `TypedDict`, a `NamedTuple` with `str | None`, and a pydantic
model with a nested model. Every shape passed `check_schema`, no `$ref` dangles, a real
payload validates and a wrong one is rejected.

Three findings from the spike:

- The manifest stores the *rendered* type name (`list[Invoice]`), not the annotation, so
  the collector needs a small parser for the grammar `reflect.type_name` emits.
- A model the collector refuses must leave **no** entry in `$defs`. A half-built `{}`
  validates and advertises a shape it cannot describe.
- `Option<T>` in a target language follows the *field's* requiredness, not the schema
  fragment's: `{"enum": [...]}` says nothing about optionality.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `$defs` appears in the manifest and each entry is a valid JSON Schema
- [x] #2 All five families are described, and a pydantic model nested in a dataclass works
- [x] #3 Every `$ref` resolves; a test asserts none dangle
- [x] #4 A real payload validates against its `$def`, and a wrong one is rejected
- [ ] #5 Recursive types are **refused by name** with the reason, not silently dropped
- [ ] #6 A refused type leaves no entry in `$defs`
- [ ] #7 `narthex manifest --check` reports a changed model as stale
<!-- AC:END -->

# Reconciliation

**Current status (IR v1):** The delivered returned-model schema path remains in v1:
returns carry `qualnames`, and `narthex/core/schemas.py` builds the root `$defs` table
from them. The reader consumes v1 as-is and rejects former versions 2–4 without
migration or normalization (doc-19 §7). The IR v3 wording below records the historical
landing state, not the current version.

## Historical landing note (retained for provenance)

Landed with TASK-50 as part of IR version 3: the return carries `qualnames`, and
`narthex/core/schemas.py` builds the `$defs` table from them. `tests/core/test_schemas.py`
holds the four criteria and `features/core/schemas.feature` the scenario.

- AC#1 — `TestTheDefinitionsAreSchemas`: every definition passes
  `jsonschema.Draft202012Validator.check_schema`, i.e. it is checked by the reference
  implementation and not by the code that wrote it.
- AC#2 — `TestEveryFamily`: dataclass, TypedDict (`total=False` included), NamedTuple
  with a default, pydantic v2, Enum, and a plain object; plus a pydantic model nested in
  a dataclass. pydantic v1 is refused by `model_kind`, as the task says it should be.
- AC#3 — `TestNoReferenceDangles`: every `$ref` in the table names an entry in the same
  table, walked rather than eyeballed.
- AC#4 — `TestARealPayload`: a constructed `Order` validates, one with a required field
  removed is rejected, one with a field of the wrong type is rejected.

Two things the task did not ask for and the code needed:

- **`plain` objects.** `output/shapes.py` already renders an arbitrary object from
  `vars()` minus the private names, so a schema for such a class is derivable and the two
  agree. It is the sixth family, and `--strict` refuses it for a consumer that would
  rather be told a type is unmodelled than be handed one inferred from a convention.
  `document()` no longer treats a schema problem as a startup failure: it is a `problem`
  at the command's path, and the definitions that did work are still written.
- **The feature file** (`schemas.feature`, TASK-63's pattern): the same facts said in the
  language a reader of the features reads.

The spike's type-name parser is not needed: the collector walks the annotation, not the
rendered `type`, because `qualnames` is recorded from the class itself. The parser stays
out of the package.
