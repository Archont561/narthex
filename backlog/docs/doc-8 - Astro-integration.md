---
id: doc-8
title: Astro integration
type: guide
created_date: '2026-12-03T22:58:46Z'
updated_date: '2026-12-03T22:58:46Z'
---

# Astro integration

One TypeScript declaration should give an Astro application its API, its Actions, its background workers and a harness for trying them. `@narthex/astro` is the integration that does it. Reconstructed from the design discussion; it was not written to a file at the time.

## 1. What the integration does

In `astro:config:setup` it:

- creates a codegen directory (`createCodegenDir`);
- registers the source files with `addWatchFile` so the IR is rebuilt on change;
- injects types with `injectTypes`;
- generates the IR, the typed client, the Actions and the worker entry points.

The IR is generated in the integration hook, not in a Vite transform, because Vite 8 and Rolldown make custom transforms fragile.

## 2. Mounting the API

Astro 7's advanced routing lets an application own `src/fetch.ts`. The design mounts a Hono app with `app.use('/api/*', narthex())` and calls it from `src/fetch.ts` before Astro's own `actions()`, `middleware()` and `pages()` handlers. `getFetchState()` is public in Astro 7. Check the Astro 7 advanced-routing API before implementing; the exact call shape was not verified.

`Astro.locals.cfContext.waitUntil()` is available on Cloudflare for background work.

## 3. Actions

Commands become Actions: typed RPC with the same validation and policy as the CLI. JSON Actions are moving to Standard Schema and are still preview, so the integration generates whatever the installed Astro version supports.

## 4. Harness

`/__narthex/[...path]` is an auth-gated admin surface generated from the IR:

- typed client and schema forms for every command;
- stream viewers for SSE;
- event tail and run timeline;
- approvals for paused workflows.

A dev-toolbar app, built with the integrations reference API, opens the harness and shows recent runs during development.

## 5. Workers from the same source

| Worker kind | Entry point |
| --- | --- |
| HTTP | `fetch` |
| Queue consumer | `queue` |
| Cron | `scheduled` |
| Durable Object | WebSocket and journal state |
| Cloudflare Workflows | `step.do`, `sleep`, `waitForEvent` |

Cloudflare Workflows are generally available; a step or event payload is limited to 1 MiB, and paid plans allow 10,000 steps per run.

## 6. The core on workerd

The napi-rs addon cannot run on workerd: its WASI target needs `SharedArrayBuffer` and threads, which edge isolates do not provide. The core is therefore compiled with wasm-bindgen to `wasm32-unknown-unknown`, with a TypeScript host bridge implementing `Host`.

## 7. Versions and adapters

- Astro 7 (released 2026-06-22) uses Vite 8 and a Rust compiler; Node 22.12 or newer is required.
- `@astrojs/cloudflare` adapter: Astro 5 → 12, Astro 6 → 13, Astro 7 → 14.
- Astro 6 and later run workerd in development through the Vite Environment API.

## 8. Constraints

- Astro does not route WebSocket upgrade requests to endpoints, so streaming uses SSE, which is portable.
- A command that needs a prompt is mounted only on the streaming route.

## 9. Homonyms to keep straight

`loader`, `action`, `middleware`, `adapter`, `session`, `env`, `worker`, `cache`, `island`, `integration`, `route`, `fetch`, `locals` mean different things in Astro and in narthex. The glossary is the authority.

## 10. Risks

- The Actions API is still moving; pin the Astro version and generate against it.
- Codegen in the integration hook must be fast; a large command tree should be cached.
- A wasm core has no threads; long-running handlers must be structured as steps.

## Sources checked during the design discussion

- Astro 6 announcement: <https://astro.build/blog/astro-6/>
- Astro 7 announcement: <https://astro.build/blog/astro-7/>
- Integrations reference: <https://docs.astro.build/en/reference/integrations-reference/>
- Toolbar apps recipe: <https://docs.astro.build/en/recipes/making-toolbar-apps/>
- Cloudflare adapter guide: <https://docs.astro.build/en/guides/integrations-guide/cloudflare/>
- Cloudflare Workflows GA: <https://blog.cloudflare.com/workflows-ga-production-ready-durable-execution/>
- Cloudflare Workflows limits: <https://developers.cloudflare.com/workflows/reference/limits/>
- napi-rs WebAssembly: <https://napi.rs/docs/concepts/webassembly>
