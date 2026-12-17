---
id: decision-3
title: Solo, serial plan
date: '2026-12-03T22:58:30Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
One person is building this. Interleaving Python and Rust work costs context switches.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Finish the pure-Python v0.1 first, then build the Rust core against the goldens full time, then rebase Python on the Rust core. The Rust IR crate may start in the last week of M2.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
About two months to a usable Python library, four to five months to both libraries, six to seven months to one core. The Rust work starts only after the IR is frozen.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Parallel tracks (needs a second engineer).
<!-- SECTION:ALTERNATIVES:END -->
