---
id: decision-20
title: v1.0 scope
date: '2026-12-03T22:58:33Z'
status: open
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The first stable release can be one face with every host, or three faces with fewer hosts.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Open. Recommended: the Python face on the Rust core with all four hosts and the conformance suite published as the contract; the Rust and TypeScript faces follow as v1.1 and v1.2.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The IR is frozen at v1.0 so later faces cannot change it. A three-face v1.0 would be narrower and later.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
All three faces with CLI and HTTP only.
<!-- SECTION:ALTERNATIVES:END -->
