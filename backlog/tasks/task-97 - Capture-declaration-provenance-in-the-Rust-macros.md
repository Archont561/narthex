---
id: TASK-97
title: Capture declaration provenance in the Rust macros
status: In Progress
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - core
  - conformance
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: medium
type: feature
ordinal: 76100
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`conformance/known-differences.json` holds exactly one entry: `source-locations`.
The IR a Rust app emits names its declarations, but not where they were
written, so a record's `source` field is populated on the Python side -- from
`inspect`, `ast` and the module and qualname the reflector sees -- and absent on
the Rust side. Anything that reports where a declaration came from, from a
diagnostic to a manifest reader, therefore behaves differently on the two faces.

The premise that this cannot change is wrong. A procedural macro expands at the
declaration site and can capture `file!()`, `line!()` and `column!()` there, or
take `core::panic::Location` through a helper that the expansion calls; the
builder the macros expand to can record what it was told. Neither
`crates/narthex-macros` nor `crates/narthex` captures any of it today -- there is
no `file!`, `line!` or `Location` use in the macro crate at all -- so the gap is
unimplemented rather than unachievable, and the difference ledger has been
carrying it as though it were a property of compilation.

What a Rust declaration's location should say is a design question with one
constraint: the IR keeps one meaning for `source`, so whatever the macros record
must be the same kind of thing the Python reflector records, and a reader that
reports a location must not have to ask which face produced it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A Rust declaration carries where it was written, through the macros and through the builder, in the field the IR already defines for it
- [x] #2 The builder accepts a location explicitly, so a declaration built by hand can supply one and a macro expansion supplies one by default
- [ ] #3 The location survives into the emitted document and into whichever surface reports provenance -- help, a diagnostic, or the manifest -- byte for byte comparable with the Python face
- [x] #4 `source-locations` is removed from `conformance/known-differences.json`, or the entry stays with evidence that names what cannot be represented and why the ledger must keep it
- [ ] #5 The fixtures that pin the IR are regenerated deliberately, and the goldens that change because of this are re-baselined in the same change rather than in a later one
- [x] #6 A trybuild or unit case proves the captured location is the declaration's, not the macro's own source or the call site of `run`
<!-- AC:END -->

# Notes

This is the cheapest of the remaining differences to close and the most
credible to a reader: a framework that can say where a command was declared is
different in kind from one that cannot, and the Python face has been the only
one able to do it.

It is also the entry whose removal changes the shape of the parity report, so
the ledger's own rule applies -- removing a difference means the harness now
compares it, not that the comparison was dropped.

# Progress

**The commands half is in** (criteria #1, #2, #4 and #6), and it did not need the
premise to be re-argued: the macros expand at the declaration, so the location was
always available.

- `crates/narthex/src/app.rs`: `Command` gains `file` and `line`, the builder gains
  `declared_at(file, line)`, and `descriptor()` fills the IR fields it used to
  hardcode to `None`. A command built by hand can pass a location; a macro expansion
  always does.
- `crates/narthex-macros/src/lib.rs`: the expansion starts the chain with
  `Command::new(name).declared_at(file, line)`, where the `file!()` and `line!()`
  tokens carry the `fn` identifier's span -- `quote_spanned!` is what makes the
  built-in macros answer with the declaration's file and line rather than this
  crate's.
- `crates/narthex/tests/macros.rs` gains
  `the_macro_records_where_the_command_is_declared`: it reads the test's own source
  and asserts the recorded line is the `async fn show(` line, so a span that fell
  back to the attribute or to `app()`'s call site fails it (criterion #6, as a unit
  case rather than a trybuild one -- the statement being made is about a value, and a
  compile-fail fixture cannot show it).
- Two comparisons that asserted byte equality between a macro-declared app and the
  same app spelled with the builder now compare *declarations*: provenance is
  removed first, because the builder spelling of one app sits at different lines than
  the macros' declaration of it. `crates/narthex/tests/reference.rs` reuses the
  `strip` helper it already had for the fixtures; `macros.rs` gains
  `without_provenance`.
- `conformance/known-differences.json`: `source-locations` **stays**, re-justified
  under #4's second branch. The entry is no longer "Rust cannot carry it" -- both
  faces carry it now -- but "the two programs cannot carry the same value", which is
  what a strip normalization is for. The reason text says so and cites the new test.

## What is left

- #3's last clause, byte-comparable provenance, cannot hold across two different
  programs; the document, the manifest, `cargo narthex explain` ("Defined at
  `file:line`."), `routes`, `deps` and `doctor` all render the location for Rust now,
  which is the observable half.
- #5 needs no re-baseline and got none: no IR fixture or golden pins a
  macro-produced document. The fixtures under `crates/narthex-core/tests/fixtures`
  are parsed documents, `conformance/` is Python-produced, and the two comparisons
  that do exercise a macro app were adjusted in this change.
- The same location is still absent for `Hook`, `Renderer` and `Dependency`
  declarations, and for the `#[app]` node itself. The harness strips those keys
  anyway, so the gap is invisible to parity and shows only in a Rust `doctor` run;
  the next increment should take them in one pass rather than one at a time.
