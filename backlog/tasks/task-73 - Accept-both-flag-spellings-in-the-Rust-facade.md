---
id: TASK-73
title: Accept both flag spellings in the Rust facade
status: Done
assignee: []
created_date: '2026-12-27T00:00:00Z'
updated_date: '2026-12-28T00:00:00Z'
labels:
  - rust
  - authoring
milestone: m-3
dependencies:
  - TASK-38
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
priority: low
type: task
ordinal: 73000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Python's engine derives a flag from the parameter's name and lets both
spellings reach the same parameter, so a command declared as `as_draft` answers
to `--as-draft` and to `--as_draft`. The Rust facade takes the name literally
(`Param::option` becomes `--{name}`, `crates/narthex/src/app.rs`), so an author
who wants the kebab spelling the help text quotes has to override the flag with
`.flag("--as-draft")` and lose the other spelling.

The worked example declares the override, because `--as-draft` is what its
README shows a reader typing, and `conformance/invoices/known-differences.json`
names the missing spelling as a surface the script must not use. Closing this
carries the rest: a document that says `--as-draft` should parse in the Rust
engine whether or not the author remembered the override.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 a flag derives from its parameter's name the way the reference does, kebab-cased, and both spellings parse
- [x] #2 the worked example drops its `.flag("--as-draft")` override and its entry in `conformance/invoices/known-differences.json`
- [x] #3 the pipeline suite's fixtures still parse, and the documents they carry are unchanged
<!-- AC:END -->

# Notes

- **The derivation.** `Param::option(name)` now derives `--{name}` the way
  Python's engine does (`crates/narthex/src/app.rs`): `as_draft` becomes
  `--as-draft`, because a flag is typed rather than spelled in the
  declaration. `.flag(...)` still overrides it.
- **Both spellings.** A flag is read as the command declares it before
  anything is compared (`crates/narthex-core/src/argv/parsing.rs`:
  `canonical_token`, `spells`), so `--as_draft`, `--as_draft=false` and
  `--no-as_draft` reach the same parameter as their dashed forms. A token the
  command does not declare keeps the spelling the user typed -- a refusal
  quotes what they wrote.
- **The evidence.** `examples/invoice-rs` dropped its `.flag("--as-draft")`
  override, `conformance/invoices/known-differences.json` no longer lists the
  underscore spelling as an unexercised surface, and the differential run now
  exercises both: the script's steps and the example's own tests cover them.
  The pipeline suite's fixtures are untouched, which is what #3 asks.
