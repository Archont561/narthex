---
id: decision-17
title: 'Events: declared domain events on a journal'
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Authors want to define events and their side effects, or call workflows from them, and to see the same facts on the CLI, in the TUI and over HTTP.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
A DomainEvent is declared, typed and versioned, and is distinct from runtime events, log records and SSE frames. ctx.emit happens after success and never under --dry-run. Delivery is at-least-once with idempotent handlers and a dead-letter sink. One append-only journal holds events, steps and approvals; CLI, TUI and HTTP are views over it.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Event schemas are part of the contract hash. Lint family E checks undeclared types, missing idempotency and missing authority paths. A worker without a terminal uses grants, envelope confirmations, approval pauses or refusal.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Treat log records as events. Emit before the handler finishes (events for failed work).
<!-- SECTION:ALTERNATIVES:END -->
