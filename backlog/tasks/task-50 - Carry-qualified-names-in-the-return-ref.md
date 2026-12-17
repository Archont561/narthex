---
id: TASK-50
title: Carry a qualified name in the return ref so $defs resolves without the app
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T00:00:00Z'
labels:
  - core
milestone: m-2
dependencies:
  - TASK-48
documentation:
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: high
type: feature
ordinal: 50000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`$defs` (TASK-51) describes a model's shape, and `returns.ref` points at it. But the
manifest is read by processes that do not have the app imported: a client generator, a
consumer of a checked-in `narthex.json`, a language server. In those, `"type":
"Invoice"` names nothing.

The fix is one field on the return entry:

    "returns": {
      "kind": "return",
      "type": "Invoice",
      "ref": "#/$defs/Invoice",
      "qualname": "invoice.models.Invoice"
    }

and `"x-narthex-kind": "dataclass"` beside `"x-narthex-model"` in `$defs`, so a generator
knows which import to write.

`__qualname__` is always available on a class; it costs nothing to record. Without it the
generated clients cannot import the model and stay at `unknown`, which is where the
client spike stopped.

This is the smallest change that de-risks the largest one, so it comes first.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Every `returns` naming a model carries `ref` and `qualname`
- [x] #2 A test resolves a manifest in a fresh process with the app **not** on the path
- [x] #3 `narthex manifest --check` reports a moved model as stale (a changed `qualname`)
- [x] #4 A primitive return (`str`, `int`) carries no `qualname`
<!-- AC:END -->

# Reconciliation

**Current status (IR v1):** The capability remains in the current format: model returns
carry `returns.qualnames` (a list of import paths), and the root `$defs` table describes
the named models. The return descriptor itself has no `ref` field. The reader consumes
v1 as-is and rejects former versions 2–4; it does not migrate or normalize them (doc-19
§7).

## Historical landing note (retained for provenance)

**Landed as IR version 3**, because doc-19 §7 required a bump when a key was added: the
return gained `qualnames`, and the document gained `$defs`. At that time, a v1 or v2
return upgraded to `qualnames: []` — the empty list was the same fact the old document
stated, so nothing was invented, and a model return kept its names only because the new
writer recorded them.

The field is `qualnames` (a list) rather than the singular `qualname` the description
sketched, for one reason: `dict[str, Invoice] | None` names two things, and a singular
key would have forced choosing one of them.

- AC#1 — `TestQualnames::test_every_return_naming_a_model_carries_its_import_path` and
  `test_a_model_is_described_in_defs_and_the_return_points_at_it`. `ref` is the return's
  own `#/$defs/<qualname>`; the definition names the model by import path.
- AC#2 — `test_a_manifest_is_read_by_a_process_that_never_imported_the_app`: a subprocess
  in a directory where `shop` is asserted *not* importable (the test proves it) reads
  `qualnames`, `$defs`, `x-narthex-model` and the field list out of the written file.
- AC#3 — `test_a_moved_model_makes_the_manifest_stale`: the model is moved to another
  module, the app is unchanged, and `narthex check` exits 1 naming `shop.billing.Invoice`.
- AC#4 — `test_a_primitive_return_carries_nothing_to_import`: `str`, `int` and `None`
  return `qualnames: []` and no `$defs` table exists at all.
