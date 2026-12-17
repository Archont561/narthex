---
id: decision-11
title: Goldens are the contract
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The Python engine and the Rust core are separate implementations. Same behaviour has to be a fact, not a claim.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
The conformance suite with deterministic goldens is the contract between implementations. A golden change is a spec change and needs a written decision. Python leads and produces the goldens; Rust must match byte for byte on stdout, stderr and exit code and emit the same manifest.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Goldens are the hardest thing to change later, so they are reviewed once and then frozen. Stage fixtures allow the Rust core to be checked piece by piece.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Semantic assertions only (weaker). Snapshot tests per implementation (allows drift).
<!-- SECTION:ALTERNATIVES:END -->
