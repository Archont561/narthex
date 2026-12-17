---
id: decision-21
title: First workflow engine driver
date: '2026-12-03T22:58:33Z'
status: open
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The first engine adapter determines how the generic driver is shaped.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Open between Temporal and Restate. Temporal has the most mature model and a Rust SDK that reached GA in September 2026. Restate is HTTP-native, has SDKs for all three languages and a single-binary server under BSL 1.1.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The spike in phase 1 should run the same step graph on both and compare approvals, timers and replay.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
DBOS or Hatchet (no Rust SDK). Cloudflare Workflows (TypeScript only).
<!-- SECTION:ALTERNATIVES:END -->
