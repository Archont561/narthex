---
id: decision-28
title: narthex 0.2 is Rust-based; the core moves through PyO3
date: '2026-12-18T00:00:00Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
decision-1 (2026-12-03) put a Rust core under a Python engine, and decision-27
(2026-12-10) measured that plan against the tree that exists and dropped it:
`core/` is 3,849 lines of which eight files reflect over typed Python directly
(`get_type_hints`, `inspect.signature`, `get_origin`) -- there is no Rust shape
for CPython's typing semantics to become -- `runtime/` is I/O-bound except
`argv/` (747 lines, portable), and `cli/` is `importlib`, `subprocess` and
`ast`. That measurement was not wrong and this decision does not dispute it: a
Rust narthex that reimplemented Python's annotation semantics would be a second
implementation of CPython, permanently behind it.

What changed is the direction for 0.2: the release line becomes Rust-based,
through PyO3, and the question is where the seam lies so the measurement stays
honoured. The seam follows the analysis. Rust takes what is portable -- the IR
(doc-19), the argv grammar (doc-18), validation, help and errors, renderers --
and Python keeps what is Python-shaped: the reflection that produces the IR,
`importlib`/`subprocess`/`ast`, and terminal and pipe I/O. The IR plus the Host
SPI is the boundary, and the goldens arbitrate byte for byte.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
narthex 0.2 is Rust-based. A Rust workspace (`crates/`) holds the portable
engine -- IR types and validation, tokenizer and binder, help and errors,
renderers, policy/DI/pipeline -- reached from Python through PyO3 (abi3,
maturin). Python keeps the reflection, the CLI wiring and I/O; it calls into
the Rust core and hosts it through the Host SPI, and Rust never reimplements
`get_type_hints`.

This supersedes decision-27's Python-only conclusion. Its measurement stands,
and so do its other clauses: the commands-only scope (decision-26) is
unchanged, the IR stays the cross-implementation contract (doc-19 section 7),
and the goldens stay byte-exact -- they now arbitrate two engines again
(task-40).

TASK-30 to TASK-42 and milestones m-3 and m-4 reopen under a hybrid: ten tasks
reopen as written (30, 31, 32, 33, 35, 36, 37, 39, 40, 41) and three are
rewritten for the PyO3 shape (34 -- the Host SPI is the seam itself; 38 -- the
crate set and wheels-versus-crates; 42 -- the launcher ships as a native binary
beside the extension). The version line moves to 0.2; v0.1.1 was never cut, and
0.2 supersedes it.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
- At adoption, TASK-30 to TASK-42 were To Do again -- 13 tasks, three rewritten
  -- and m-3 and m-4 carried reopened reconciliation notes. Subsequent
  implementation has since closed the delivered stages; the current per-task
  statuses and reconciliation notes are authoritative. The drop notes inside the
  tasks stay as history, so a reader who finds one arrives at both decisions.
- doc-16's header ("a plan that will not run") is superseded: phase 2 is live
  again, scoped to the portable slice behind the IR and the Host SPI.
- TASK-47's trigger -- a port author asking which prose spec they need -- can
  fire again; it is To Do again, still unstarted by design.
- TASK-9's stage-runner criterion (#2) gains its consumer: task-30 and task-31
  name stage fixtures. TASK-9 itself stays Done; the work is tracked in m-3.
- The reflection boundary is a rule, not a preference: a feature that needs
  Python's typing semantics stays Python-side or crosses the Host SPI. The
  eight reflector files decision-27 counted are the evidence for it.
- The wheel matrix, the second language and a release pipeline return
  (task-41, task-38, CI). The ~2 ms launcher goal is back on the table as a
  native binary (task-42).
- The parity harness (task-37) and the engine flag (task-40) are how the claim
  "behaves exactly like the Python reference" is demonstrated rather than
  assumed.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Stay Python-only and let decision-27 stand as final. Rejected: 0.2 is
Rust-based by direction; the measurement informs the boundary, it does not
veto it.

Port `core/` including the reflection, reproducing `get_type_hints` in Rust.
Rejected: still decision-27's finding -- a second implementation of CPython's
typing semantics, permanently behind the original.

Bind at the argv layer only: Rust parses, Python executes everything else.
Rejected: too thin to be an engine. Validation, help and errors and renderers
are the byte-exact surface the goldens pin, they are portable, and leaving
them in Python keeps two implementations of the contract the IR exists to
unify.
<!-- SECTION:ALTERNATIVES:END -->
