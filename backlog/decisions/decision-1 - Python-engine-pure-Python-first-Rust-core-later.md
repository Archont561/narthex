---
id: decision-1
title: 'Python engine: pure Python first, Rust core later'
date: '2026-12-03T22:52:41Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
A usable Python library is wanted quickly, and the IR shape is the expensive unknown. Binding Python to a Rust core through PyO3 from day one would put wheels, the async bridge and proc-macro friction on the critical path before the IR is known.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
v0.1 ships a pure-Python reference engine. The Rust core (narthex-core) is written against the frozen IR v0 and the goldens, and replaces the Python engine through PyO3 in M4. The pure-Python engine stays in the package as the differential-testing oracle.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
About 3,000 lines of Python are written to be replaced. Parity between the two engines is proven by the conformance suite rather than by shared code. Packaging stays simple until M4.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Rust core with PyO3 from day one: one implementation and no migration, but a slower start and packaging on the critical path. Deciding after the walking skeleton: deferred, because the skeleton answered it.
<!-- SECTION:ALTERNATIVES:END -->
