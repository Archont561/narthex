---
id: decision-18
title: Astro integration through codegen and Hono middleware
date: '2026-12-03T22:58:33Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
A TypeScript author should define one interface and get the main server, the workers and a harness from it.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
@narthex/astro generates the IR, the typed client, the Actions and the worker entry points in astro:config:setup, and mounts Hono middleware from src/fetch.ts before Astro's own handlers. The harness lives at /__narthex/… and a dev-toolbar app opens it. On workerd the core is compiled with wasm-bindgen, because the napi-rs addon cannot run there.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The Actions API is still moving, so the Astro version is pinned. Astro does not route WebSocket upgrades, so streaming uses SSE. Codegen must be fast enough for the integration hook.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
A Vite transform for IR generation (fragile on Vite 8 and Rolldown). A separate server process.
<!-- SECTION:ALTERNATIVES:END -->
