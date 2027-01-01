---
id: m-8
title: "M8 An idiomatic Rust face at feature parity"
---

# Description

Make a Rust author's experience the equal of a Python author's, and prove it
with the same evidence the runtime already uses. M5 (m-5) defined the parity
contract for the features both faces share and M7 (m-7) hardened the 0.2 line;
this milestone owns the asymmetries those two left open, which are visible to a
developer who depends on `narthex` from crates.io rather than from a wheel.

An audit of the tree on 2026-12-31 found the runtime parity real and the
authoring parity partial. The invoice pair passes the same 46 steps, the
pipeline fixtures agree on 22 cases across six channels, and the feature matrix
holds 16 rows -- but five of them are `python_host`, and one of those is a
command group that `crates/narthex/src/app.rs` mounts into *every* root's IR
while its bodies are located in `narthex.shell.commands`. A Rust binary
therefore declares `myapp shell completion bash` in its own help and has no way
to answer it. Settings and agents/MCP have no Rust counterpart at all, and
declaration provenance exists only where Python reflects over source.

decision-29 records the premise: two first-class authoring faces over one
runtime. The wheel stays the delivery vehicle for Python authors, who never
build Rust; crates.io carries the Rust face, which is why TASK-38's publication
criterion gates this milestone rather than trailing it.

# Proposed functionality

- [ ] TASK-94: serve the `shell` group natively, so a Rust binary answers
  `shell`, `shell completion`, `shell completions`, `shell install` and
  `shell uninstall` instead of declaring commands whose bodies live in Python.
- [ ] TASK-95: give Rust authors settings -- typed values, the same layering of
  defaults, files, environment and `--set` overrides, the same secret handling,
  and a native `config` group.
- [ ] TASK-96: give Rust authors agents and MCP, over the core's optional `mcp`
  feature, with the same tool names and result rendering as the Python service.
- [ ] TASK-97: capture declaration provenance in the macros, so help and
  diagnostics can say where a command was declared, and close the one remaining
  entry in `conformance/known-differences.json`.
- [ ] TASK-98: make the feature matrix a gate -- `shared` or a classified
  reason that fails when it goes stale -- and extend the parity script to the
  service groups it never runs.
- [ ] TASK-99: publish docs.rs metadata and raise the Rust reference to the
  depth of the Python one.
- [ ] TASK-100: write the Rust tutorial from install to publish, so the path a
  Rust author takes is documented and smoke-tested against the published
  crates.

# Completion evidence

- [ ] Every row of `conformance/feature-matrix.json` is either `shared` or
  classified with a reason that a test fails on when the reason stops being
  true.
- [ ] The invoice pair passes an extended script that includes `shell`,
  `completion`, `config` and `agents` steps, with
  `conformance/invoices/known-differences.json` still empty.
- [ ] On a clean machine, `cargo install narthex-tools`, `cargo narthex new
  myapp`, `cd myapp` and `cargo run -- --help` all succeed against the
  published crates.
- [ ] The only pipeline difference left, `source-locations`, is closed by
  macro-captured provenance or re-justified with evidence that it cannot be.
- [ ] docs.rs builds the four crates with all features, and the Rust reference
  covers the builder, the macros, the `Host` trait and the services.
- [ ] `backlog-lint`, the conformance gate and the crate tests stay green, and
  no Linux-only or Python-only shortcut is used to reach any of the above.

## Evidence index

The service groups are declared in `crates/narthex/src/app.rs` (`shell()` and
the root's service mounting) and implemented for Python in
`packages/narthex/src/narthex/shell/` and
`packages/narthex/src/narthex/settings/`. The classification is
`conformance/feature-matrix.json`, whose authority is decision-28; the runtime
difference ledger is `conformance/known-differences.json` and the scenario
script is `conformance/invoices/script.json`. The authoring contract is
`backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md`
and the delivery model is
`backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md`. The
premise is
`backlog/decisions/decision-29 - Two-first-class-authoring-faces-at-parity.md`.

## Dependencies

Milestone m-8 adds one crate: `rustyline`, with default features off, behind a
`session` feature on the `narthex` facade, for the interactive session in
TASK-94. Everything else it needs is already in the tree -- `toml_edit`,
`terminal_size` and `rmcp` are staged in `[workspace.dependencies]` (the last
also behind the core's `mcp` feature), `assert_cmd`, `proptest` and `trybuild`
are in the lock, and TASK-97, TASK-99 and TASK-100 need no crate at all
because provenance is a macro's own `file!` and `line!`, docs.rs is metadata,
and a tutorial is prose that CI executes.

No crate lands ahead of the code that reads it: the rule in
`crates/narthex-core/Cargo.toml` counts a dependency nothing reads as a warning
the gate fails on. A manifest change is therefore the second half of a task,
not its first, and it drags the airlock behind it -- `cargo-lock` writes the
lock back to the branch, `isolock-plan` re-derives the plan and the ingest
pins, and `isolock.yml` publishes the payloads for the `cargo` registry and
then the profile, one dispatch at a time.

# Status

In Progress. Filed 2026-12-31 under decision-29, from an audit of the 0.2
tree. The tasks are independent except where they are noted; TASK-94 to TASK-98
are the parity core, and TASK-99 and TASK-100 depend on TASK-38's publication
criterion, because a tutorial and a docs build need crates that resolve.

The first increment landed the same day at the two ends of the milestone:
TASK-98's matrix guard, which now fails on the rows this milestone exists to
move, and TASK-99's docs.rs metadata, which needs no compiler and no publish to
be right. Both are the parts a session without a Rust toolchain can still land
and verify; the rest of the milestone needs one, and says so in its tasks.

The second increment closed the fourth exit criterion's other half (TASK-97): the
Rust macros now record the file and line a command is written on, through
`Command::declared_at`, so `source-locations` stopped being a difference in
capability and became one of value -- two programs, two paths, one meaning. The
entry stays in the ledger with that reason and with a test behind it. What is left
in the milestone is what needs a Rust toolchain to build and what needs TASK-38's
publication: TASK-94 to TASK-96, TASK-100, and the second half of TASK-98.
