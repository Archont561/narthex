---
id: decision-14
title: Durability through ports and adapters
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Queues, workflow runners and storage already exist. Implementing retries, scheduling, history, locks or storage again would be wasted work and a source of bugs.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
The framework owns the contract (ids, envelopes, step graphs) and rents the durability. Seven ports: TaskQueue, EventBus, Scheduler, WorkflowEngine, Journal, BlobStore, Lease. Adapters report capabilities, and a declaration that needs more is refused at startup. The framework keeps three tables of its own: outbox, inbox, journal. Local mode uses in-process and SQLite adapters.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The port conformance suite runs against every adapter. The framework never implements a broker, a scheduler, a workflow history or a lock service.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
A built-in durable queue and workflow runner (more to maintain, less portable).
<!-- SECTION:ALTERNATIVES:END -->
