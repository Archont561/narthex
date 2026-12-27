---
id: TASK-74
title: Draw the framework's own tables and errors the way the reference does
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
priority: medium
type: task
ordinal: 74000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The differential harness runs both invoice apps over one script and compares the
exit code, both streams and the ledger. Everything the apps themselves say now
matches, with the app-declared renderers declared as TASK-72's to port. What
still differs is what the *framework* draws on its own:

- **a table.** `report` and `summary` lay rows out themselves; Python draws the
  box table, the Rust engine draws the plain grid. The rows and their alignment
  agree, the borders do not.
- **an error.** Python draws the error and its hint as a tree under the app's
  name; the Rust engine prints the same words indented under the app's name.

Both are presentation the engine owns rather than the app, so neither can be
declared away by an app-declared renderer: it is the two engines' own drawing
that has to converge. `conformance/invoices/known-differences.json` names each
step and channel today, and an entry that stops differing fails the harness, so
the file asks for this rather than tolerating it.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 a table is drawn as the reference draws it, borders and padding included
- [x] #2 a failure and its hint are drawn as the reference draws them, under the app's name
- [x] #3 the entries `conformance/invoices/known-differences.json` lists for these channels are deleted, and the harness passes with them gone
<!-- AC:END -->

# Notes

- **The layout, not a table crate.** `render/rich.rs` draws the reference's
  drawing from Rich's own rules rather than laying it out again: a box
  (`box.SQUARE`, or `box.ASCII` on a terminal that may not be written to with
  box-drawing characters), every column as wide as its widest cell plus one
  space of padding a side, the header ruled off from the body, a column of
  numbers on the right when every cell of it is a number (`output/rich.py`'s
  `_is_number`), and a title, when there is one, on a line of the box's own
  width. The widths are display widths, from `format::display_width` -- the
  same table the plain layouts measure with -- so a wide character costs two
  cells here as it does there. That is doc-31's row: the bytes are Rich's, so
  a table crate that lays out its own would be a different answer.
- **The tree.** `_branch`'s shape, one level at a time: the hidden root's own
  children stand at the margin, every level below carries `├──`, `└──` and,
  under a child that is not the last, `│`, each followed by a space (four
  columns of guide). A leaf is `label: value`, a branch `label:` with its
  children under it.
- **Which layout an app gets.** The reference picks Rich when it can import
  it; Rust has no such conditional, so `render::Layout` is what an app asks
  for -- `App::builder(...).output(Layout::Rich)`, the builder's spelling of
  `App(..., output=RichOutput())` -- and `Layout::Plain` is the default. The
  pipeline draws `view` and `tree` through the layout, so the failure report
  and the records path change together and neither output class knows about
  the other. `render/plain.rs` is untouched: every fixture golden is its
  bytes, and the pipeline suite still states `Layout::Plain` per case.
- **The example chooses Rich**, because its Python twin is running with the
  extra installed; `narthex-py` does the same, since the Python host it
  stands in for draws with Rich whenever it is importable.
- **The evidence.** `conformance/invoices/known-differences.json` is empty --
  `ledger#6`'s box table, `secret#3`'s pretty failure and the five refusals'
  error trees are the same bytes on both sides now -- and
  `crossgrain run invoices-parity` says `invoices-parity: 46 case(s) identical`,
  without the parenthesis that used to count what was left. The tests in
  `render/rich.rs` pin the frames: the report's box with its right-aligned
  numbers, the titled box, the ASCII box, the record grid and the trees at
  one, two and three levels -- plus the leaf that stands at the margin when a
  top-level entry has no guide of its own.
- **What is not drawn.** Colour (the engine writes no ANSI without a
  terminal, and a style nothing reads would be a lie), the caption row of a
  table (`_captioned` has no caller in the engine), and folding of a table
  wider than the terminal: Rich would wrap its cells, and the engine's
  tables are not that wide.
