---
id: decision-29
title: Two first-class authoring faces at parity
date: '2026-12-31T00:00:00Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
decision-28 made narthex 0.2 Rust-based through PyO3: the portable engine
moved into `crates/`, Python kept the reflection that produces the IR, and the
Host SPI became the seam. That decision named the *runtime*. It did not say
whether the Rust authoring surface is a product in its own right, and the tree
that followed answered the question by accident: Rust is where the engine
lives, and Python is where the features are.

The evidence is in the parity files rather than in prose. On 2026-12-31 the
invoice pair passes the same 46 steps with an empty
`conformance/invoices/known-differences.json`, and the pipeline fixtures agree
on 22 cases across six channels -- the runtime parity is real. The authoring
surface is not:

- `crates/narthex/src/app.rs` mounts a `shell` group into every root's IR, with
  `completion`, `completions`, `install` and `uninstall` each `.located` in
  `narthex.shell.commands` and an interactive session as the group's own
  command. The doc comment beside `Command` is explicit: the body lives "for a
  host that owns it elsewhere". A Rust-only binary owns it nowhere, so it
  advertises four commands and one session it cannot run.
- `conformance/feature-matrix.json` classifies 16 rows: 11 `shared` and 5
  `python_host` -- `service.settings`, `service.shell-completion`,
  `service.agents-mcp`, `tools.project-scaffolding` and
  `tools.client-generation`. The first three have no Rust implementation at
  all. The other two do have one -- the native toolkit scaffolds projects and
  generates clients -- and are still classified `python_host`, because the
  matrix measures cross-entry-point parity rather than the existence of a
  native command, as its own scope field says. That distinction is the one
  TASK-98 has to make executable.
- `conformance/known-differences.json` holds one entry, `source-locations`,
  because nothing in the macros records where a declaration was written.
- `cargo narthex new` already generates a real Rust application -- and writes
  `narthex = "0.2"` into its `Cargo.toml`, which resolves only once the crate
  is published (TASK-38, criterion #1).

So the Rust path exists, is written, and is unreachable: the best-documented
Rust journey in the repository produces a project that cannot build, and a
Rust developer who gets past that finds help entries with no behaviour behind
them.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
There are two first-class authoring faces over one runtime. A developer who
installs `narthex` and `narthex-tools` from crates.io gets the same feature set
as a developer who runs `pip install narthex`, expressed idiomatically in Rust:
a declaration, `fn main`, and the commands a Python app has, including the
service groups.

Parity is measured, not asserted. Every row of
`conformance/feature-matrix.json` is `shared`, or carries a classification with
a reason that fails a test when the reason stops being true -- the discipline
`conformance/known-differences.json` already applies to the pipeline. "No
differences" must not mean "no differences in the commands the harness chose to
run".

Settings and agents/MCP are Rust features, not a Python privilege: typed
settings with the same layering, secret handling and `config` group, and agents
with the same tool surface over the core's optional `mcp` feature. Milestone
m-8 owns them, with tasks 94 to 100.

The runtime stays one, and the delivery model does not change. Python reaches
it through the PyO3 extension inside the wheel; a Python author never builds
Rust. A per-app native launcher binary is rejected: TASK-42 is rewritten to the
manifest path the installed wheel can answer itself, and its target is the
interpreter floor rather than a native start. crates.io publication becomes the
milestone's entry ticket, because the scaffolding already points at it.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
- Milestone m-8 is created with TASK-94 to TASK-100. TASK-94, TASK-95, TASK-96
  and TASK-97 close the asymmetries above; TASK-98 turns the matrix into a gate
  in both directions; TASK-99 and TASK-100 depend on TASK-38's publication
  criterion.
- decision-28's consequence that "the ~2 ms launcher goal is back on the table
  as a native binary" is withdrawn for the CLI face. TASK-42 keeps the intent
  and loses the artifact: help, version, completions and usage errors answer
  from a manifest the wheel ships, at the interpreter floor -- measured on
  2026-12-31, median of twenty runs, CPython 3.11 on Linux: about 10 ms for a
  bare interpreter, 45 ms for one that imports `importlib.metadata`.
- TASK-47 is Dropped. Its criterion waits for a port author to name one of five
  prose subjects; three of the five have machine authorities, two were answered
  as fixtures, and the contract a port author would actually ask for is now
  doc-30 plus this milestone's gate.
- The feature matrix becomes load-bearing rather than descriptive: a `shared`
  row is a claim with a scenario behind it, and a classified row carries a
  reason the gate can invalidate.
- Documentation obligations follow the features: docs.rs metadata for the four
  crates, the Rust reference to the depth of the Python one, and a tutorial
  whose commands are smoke-tested against the published crates.
- The Rust example (`examples/invoice-rs`, 341 lines of declaration against
  Python's 200) is not evidence of parity by itself and is not asked to become
  so; the matrix and the script are.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Keep Rust as the port of record: the suite proves the engine behaves the same,
and authoring stays Python. Rejected: the audit shows the Rust crates are
advertised to authors already -- `cargo narthex new`, doc-30's parity table, the
`cli` feature's default-on promise -- and a declared command with no body
behind it is a defect in the product, not a boundary between layers.

Declare settings and agents/MCP Python-exclusive for the 0.2 line and move the
matrix rows to a documented exclusion. Rejected by the owner decision of
2026-12-31: both become Rust features, and an exclusion there would contradict
the premise that the two faces are equal.

Ship a per-app native launcher to reach a 2 ms start. Rejected: it requires
every Python author to build Rust, which contradicts the wheel model that the
same owners fixed, and it buys 20 ms that no user can perceive on a command
line.

Wait for a 1.0 to close the matrix. Rejected: the gap is user-visible today,
`cargo narthex new` produces a project that does not resolve until publication,
and every release made in the meantime would carry help entries for behaviour
that does not exist.
<!-- SECTION:ALTERNATIVES:END -->
