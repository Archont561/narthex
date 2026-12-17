---
id: decision-5
title: The IR is the hub; every surface is a projection
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The same command has to behave identically on the CLI, over HTTP, in a TUI and in a worker, in three languages. Separate declarations per surface would drift.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
One versioned IR with stable command.id and param.id is the contract. The core owns parse, policy, config, DI, loaders, handler, render and exit. CLI, TUI, HTTP, worker and every external document (OpenAPI, AsyncAPI, MCP, OpenCLI, SKILL.md) are projections of the IR, and external documents are lossy.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The IR shape is the expensive decision and must be reviewed against all faces before it is frozen. Projections need drift checks.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Per-surface declarations. A host-owned pipeline with a shared schema (higher drift risk).
<!-- SECTION:ALTERNATIVES:END -->
