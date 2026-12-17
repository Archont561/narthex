---
id: decision-10
title: Canonical formatting for parity
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Python and Rust format floats, measure display width, order JSON keys and wrap text differently. Byte-identical goldens are impossible without shared rules.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Floats use the shortest round-trip representation, with exponent form when the decimal exponent is below −4 or 16 and above. Datetimes are RFC 3339 with Z for UTC. Durations use Go-style syntax such as 1h30m. Display width follows one shared fixture, with ambiguous width counted as 1. JSON key order is model field order. Wrapping is greedy on spaces with a hard break for long words.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Both implementations need canonical formatters and a shared fixture of floats and strings. `serde_json` must use `preserve_order`.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Compare parsed JSON instead of bytes (weaker goldens). Avoid floats in goldens (hides the problem).
<!-- SECTION:ALTERNATIVES:END -->
