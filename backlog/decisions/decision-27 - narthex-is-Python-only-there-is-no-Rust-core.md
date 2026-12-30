---
id: decision-27
title: narthex is Python only; there is no Rust core
date: '2026-12-03T00:00:00Z'
status: superseded
---

# Context

> **Superseded by decision-28 (2026-12-18).** The Python-only conclusion and the
> drop notes below are historical. They remain as the measurement and rationale
> for that interval; decision-28 defines the current Rust-backed direction.

<!-- SECTION:CONTEXT:BEGIN -->
decision-1 (2026-12-03) chose a Rust core with a Python engine in front of it, and
decision-13, decision-14 and doc-13 built on that: one runtime, three authoring
experiences, a launcher that answers `--help` in ~2 ms without importing an
application. TASK-30 to TASK-42 were written to carry it out, and m-3 and m-4 are its
two milestones.

On 2026-12-10 the port was measured rather than assumed, against the tree that exists.
The count is what decided it:

- `core/` is 3,849 lines in 26 files, and 8 of those files do the reflecting over typed
  Python directly -- `get_type_hints`, `inspect.signature`, `get_origin`, the annotation
  grammar, the conversion of a value to its annotation. That is the product, not
  transport: there is no Rust shape for `get_type_hints` to become, and a
  reimplementation is a second implementation of Python's own typing semantics,
  permanently behind it. The other 18 are the shapes those reflections produce.
- Of `runtime/` (2,625 lines in 13 files), only `argv/` (747 lines) is portable.
  `host.py` and `interaction.py` (542 lines) are I/O-bound: they wait on a terminal and
  a pipe.
- `cli/` (2,473 lines) is `importlib`, `subprocess` and `ast` throughout.

A Rust core would therefore have replaced about 750 lines of parseable logic and
required the 3,849 lines it is supposed to be the engine *for* to be rewritten in Rust
as well -- the port was not a port of the framework, it was a rewrite of Python's
annotation semantics plus Python's process model.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
narthex is Python only. There is no Rust core, no `narthex-core`, `narthex-macros`,
`narthex-py` crate, no launcher, no `narthex build`, and no `crates/`. The workspace is
one Python package. It sat at `packages/narthex-py/` when this was decided; it is
`narthex/` at the root now, because the `packages/` nesting was written when a docs site
and a second distribution were expected and neither arrived. Nothing in this decision
turns on the path.

What the port was meant to protect survives, because it was never Rust: the IR
(doc-19) and `narthex manifest --check` as a contract a second implementation can be
held to. That contract is unchanged and remains the plan for any other engine. What is
given up is a ~2 ms launcher fast path, which no user of a shell command can perceive
against Python's own start-up.

The commands-only decision stands (decision-26): no HTTP surface, ever; the second
surface is MCP tools for agents, and it is in scope.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
- TASK-30 to TASK-42 are Dropped, and so is m-4 ("one core"). m-3 ("Rust v0.1") is
  Dropped too: it was the milestone those tasks belonged to. They are kept rather than
  deleted, because a reader who finds a reference to them should arrive at this record.
- doc-16 ("prototype first, then port") describes a plan whose second half is gone; it
  carries a header saying so.
- doc-15 ("lint, check, build, dev") listed `build` as a toolchain verb. There is no
  Python equivalent: `build` existed to produce the launcher, and the launcher is gone.
- The IR is now the *only* cross-implementation artifact, so its versioning discipline
  (doc-19 §7) is load-bearing rather than aspirational: a key added to a document is a
  version bump, and a reader refuses a version it does not know.
- The goldens stop being a parity harness between two engines and become the shipped
  contract of one. They are still the thing a second implementation is tested against,
  which is why they stay byte-exact.
- Anything that was justified *solely* by the port -- `ctx.console` being a small
  engine-owned API, backend neutral formatting -- is now a preference, not a
  requirement. It is kept, because a stable output format is worth having on its own
  merits, but a future change may weigh it differently.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Keep the Rust core for the launcher fast path alone, as a thin `--help` reader over an
embedded manifest, and leave the engine in Python. Rejected: it buys ~2 ms at the cost
of a second language, a wheel matrix and a release pipeline, and the manifest reader is
one of the pieces `narthex manifest --check` already keeps honest in Python.

Port anyway, accepting that `get_type_hints` semantics must be reproduced. Rejected:
the reflection *is* the framework, so this is a rewrite that must track CPython, and
its correctness would be measured against the thing it replaced.
<!-- SECTION:ALTERNATIVES:END -->
