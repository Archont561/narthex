---
id: TASK-96
title: Agents and MCP for Rust apps
status: In Progress
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2027-01-02T00:00:00Z'
labels:
  - rust
  - api
  - conformance
milestone: m-8
dependencies: []
documentation:
  - backlog/docs/doc-30 - Rust-authoring-parity-crates-features-and-macros.md
  - backlog/docs/doc-10 - Transports-and-capabilities.md
priority: medium
type: feature
ordinal: 76000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`service.agents-mcp` is `python_host` in `conformance/feature-matrix.json`, and
it is the deepest of the five asymmetries, because it is not a command body
that moves: it is a second transport.

On the Python side, `packages/narthex/src/narthex/agents/` holds the whole
surface -- `commands.py` for the built-in `agents` group (`agents mcp` and
`agents skill`), `mcp.py` for the server, `transport.py` for the stdio transport
and the drain that keeps pipelined requests from losing their answers,
`skill.py` and `tool.py` for the skills a tool exposes and the tool itself,
`exposure.py` for the rule that decides which commands appear as tools (the
command's own `mcp=` wins, then the nearest group's), and `ports.py` and
`service.py` for the seam. The protocol is spoken by the MCP Python SDK.

On the Rust side, `narthex-core` already carries `rmcp` behind an optional
`mcp` feature, and the facade exposes neither the group nor the feature. So the
Rust face has an unused dependency and no capability.

The parity target is the wire, not the code: a client that connects to a Rust
app's `agents mcp` must see the same tool list, the same input schemas, the
same result rendering, the same error shapes and the same stderr routing as it
sees from the Python app with the same declarations. Whether that is achieved
with `rmcp` or with the core's own framing is an implementation choice this
task makes and records.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `myapp agents skill` prints the same skill document as the Python face for the same declarations
- [ ] #2 `myapp agents mcp` serves MCP over stdio from a Rust binary, with no Python runtime involved, using `rmcp` or the core's framing -- the choice and the reason are recorded in the task or the code
- [ ] #3 `tools/list` returns the same tools, in the same order, with the same names, titles, summaries and input schemas, for the same declarations on both faces, compared in a conformance step
- [ ] #4 `tools/call` returns the same result shape, routes console output to the server's stderr and returns a tool error for a missing or refused input, matching the Python face's messages
- [ ] #5 The exposure rule is implemented natively: a command's own `mcp=` wins, then the nearest group's, and the group itself is not exposed
- [ ] #6 Progress reporting appears when the client asks for it and stays absent when it does not, with the same protocol messages as the Python face
- [ ] #7 The transport does not lose answers to pipelined requests when the client closes its side, which means the drain the Python transport implements has a native equivalent or a recorded reason why the Rust SDK makes it unnecessary
- [ ] #8 `service.agents-mcp` leaves `python_host` in `conformance/feature-matrix.json`, or carries a reason naming the part that stays Python-side
<!-- AC:END -->

# Progress

## The projection, from one declaration

`crates/narthex-core/src/agents/` is the reference's `narthex/agents/` read
from the IR instead of from a live tree. `exposure` walks the document into
`Target`s — the words that reach a command and the groups above them — and
applies the reference's order: a built-in command is never exposed, the
command's own `mcp=` wins, then the nearest group's, then the app's
`expose=[...]`, which narrows exposure to the first word after the app's name.
`problems` refuses the two declarations the reference refuses: two tools joined
to one name (`agents mcp: two tools would be named 'demo_report_forced'`) and an
exposed command that needs a secret input (the reference's sentence, byte for
byte).

`tool` projects `tools/list` from the declaration: the name is the path with
underscores, the description is the summary and the long description, and the
input schema is the JSON Schema of each input plus the `dry_run` switch. An
enumeration is its choices, a sequence an array of its items, a mapping an
object, and a type the vocabulary does not name `{}` rather than something
untrue.

`skill` renders the skill document the template renders: the frontmatter, the
heading, every exposed command with its inputs in tree order, the root flags
from `help::global_flags` — the one table help uses — and the settings.
[`Policy`] carries what the document cannot: the server's name and the app's
own narrowing.

## The fixtures, and what measures them

`conformance/agents/` holds three files the reference produced from one
declaration (`surface.json`, `tools.json`, `skill.md`), written by
`python -m narthex_repo.agents_fixtures` (`crossgrain run agents-fixtures`) and
checked by `agents-fixtures-check` in the gate. The declared surface is
deliberate: a hidden group with a command that opts back in, a hidden group with
nothing opted back in, an enumeration with a description, a sequence with a
factory default, a secret input with a default, a command with no summary, and a
settings model with one secret.

`crates/narthex-core/tests/agents.rs` reads `surface.json`. projects the tools
and the document, and compares byte for byte; it also holds the exposure rule,
the narrowing, both refusals, and that no built-in word (`agents`, `config`,
`shell`) ever becomes a tool. The fixtures carry no locations, so regenerating
them after an edit of the generator cannot fail for a reason that is not a
difference.

## The facade a Rust app declares

`crates/narthex/src/agents.rs` is the reference's `narthex/agents/commands.py`
from the builder's side. `.agent(Agent::new())` on the builder declares the
surface and mounts the group between `config` and `shell`, which is where the
reference mounts it; `.named(...)` and `.expose([...])` are `Agent(name=...,
expose=[...])`. Exposure is declared on the tree the way Python declares it:
`Builder::mcp(false)` on a group and `Command::mcp(true)` on a command inside
it, and the IR carries both -- a new field on each, written by the facade so
`narthex-core` reads one shape from either face.

The group's two commands keep the reference's `module`, `qualname`, `builtin`,
`context`, `returns` and `depends` exactly, including `get_host` crossing as
`Host` with its qualname, so `surface.json` and a Rust binary's document are the
same file. `skill` answers from an `Archive` -- an `Arc<OnceLock<Node>>` the
assembly fills once the tree is walked, because the group is mounted before
that walk. `narthex.agents.service:get_agent` joins the host's
`SERVICE_PROVIDERS`, the way the shell, host and settings providers did.

`crates/narthex/tests/agents.rs` declares the fixture app with the builder and
compares, without a Python process: the `agents` group's IR node, the mount
order, `tools/list` (the committed `tools.json`), the skill document byte for
byte (the committed `skill.md`) and the tool names. That is the whole of AC#1
and AC#3 for a Rust-rooted app.

## What is left

- The server: `agents mcp` over stdio from a Rust binary, the tool calls
  through the pipeline, console output on the server's stderr, tool errors for
  refused input, and progress notifications only when the client asks.
- The drain, or the recorded reason the Rust transport does not need one.
- The conformance step for `tools/list` and `tools/call` on both faces, and the
  matrix row.
- One known gap this slice records rather than guesses: the IR carries one
  `default` field, so an input whose default is `null` and an input with a
  `default_factory` are indistinguishable, and the projection treats both as
  "no default" (the reference omits the default for the factory and writes
  `null` for the other). Closing it means an input-level flag in the IR, with
  both writers and `demo.json` regenerated -- a change to the contract, not to
  this projection.

# Notes

The drain in `transport.py` is the subtle part and the one most likely to be
lost in a port: the Python SDK's low-level server stops the moment its input
ends, so a client that pipes requests and closes at once would never see the
answers. A Rust face that speaks first and corrects later would pass a
handshake test and fail a real client.

The `mcp` feature belongs to `narthex-core`, which decision-28 keeps free of
Python and of the metacrate. Whether the facade gains an `agents` feature to
match is part of this task's design, and follows the rule in doc-30: `cli` may
use the core's parser, the core never depends on the facade.

# Dependencies

`rmcp` is already declared in the workspace with `server` and `transport-io`,
and in `narthex-core` behind the `mcp` feature, so this task wires code to a
staged dependency instead of adding one. No schema crate: tool input schemas
are projected from the IR, and doc-32 section 3 keeps `schemars` out until
there is a meta-schema to validate against.

The async runtime is the workspace's `tokio` with defaults off and `rt` only;
`rmcp`'s transport brings the I/O features it needs through feature
unification, so the pin stays narrow.
