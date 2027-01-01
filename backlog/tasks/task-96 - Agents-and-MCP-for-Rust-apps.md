---
id: TASK-96
title: Agents and MCP for Rust apps
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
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
