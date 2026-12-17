---
id: doc-3
title: Roadmap
type: guide
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T23:07:01Z'
---

# Roadmap

Sequence by risk, not by feature. Get the IR frozen with a pure-Python prototype, put the Rust core behind it, build the product surfaces once in the core, and only then complete the Rust and TypeScript faces. Durations assume two or three engineers; the gates, not the dates, are the plan. The first libraries are the first phases of this roadmap compressed to CLI-only; see the plan doc for milestones M0–M4.

| Phase | Goal | Rough duration | Exit gate |
| --- | --- | --- | --- |
| 0. Foundations | Name, claims, constitution, first ADRs, repository, CI | 2–3 weeks | Names claimed; the identifiers that are painful to change are fixed; constitution and ADRs merged |
| 1a. Walking skeleton (Python) | One command on CLI, HTTP, worker and a TUI tree, from one declaration | 4–6 weeks | Demo runs; 20–30 conformance scenarios green; manifest and slicer exist |
| 1b. Breadth and freeze (Python) | Every declaration in the IR; lint; three example apps; three-face review; spikes | 6–8 weeks | Suite green; IR stable for 3–4 weeks; three-face table complete; Python API frozen; specs and ADRs written |
| 2. Rust core behind Python | Replace the engine stage by stage; fast path; wheel; toolchain core | 3–5 months | Suite green on the Rust engine; differential runs clean; `--help` within budget; API unchanged; thin Rust and TS slices pass a subset |
| 3. Product surfaces | Build profiles; worker ports, events, workflows; TUI; HTTP projections; observability | 3–4 months | Examples pass under `cli`, `tui`, `server`, `worker`, `local`, `ux`; split builds interoperate; TUI goldens green; `check` in CI |
| 4. Rust face | Full macros, one binary per profile, ratatui native leaves, widget packs | 2–3 months | Unmodified suite passes; byte-identical parity with Python |
| 5. TypeScript face and Astro | IR from TypeScript, napi binding, Node, Bun and Cloudflare packaging, `@narthex/astro` | 3–4 months | Suite passes through napi; parity across faces; Astro demo with API, Actions and worker from one declaration |
| 6. Ecosystem | Engine drivers, more adapters, plugins, docs, signing, target matrix | ongoing | Each adapter passes the port suite; docs generated from the IR |

About 3–4 months to a frozen IR, about a year to v1.0 of the Python face, and 18–24 months to all three faces.

## What changes from the development plan

- **Phase 1 gains the slicer**: `expose`, `triggers`, capability `requires`, profiles and per-profile manifests. These are IR questions, and a monolithic prototype would bake in the wrong assumption.
- **Phase 1 gains a minimal worker and journal**, for the same reason: the step graph and the ports are IR and spec questions.
- **Phase 2's gate gains a thin slice of the other two faces**: one command in Rust macros and one in TypeScript through the core. It costs 3–4 weeks of one engineer and is the best insurance against a Python-shaped IR.
- **Product surfaces move ahead of the Rust and TypeScript faces**, because they are built once in the core and every face inherits them.
- **MCP and the harness move from "leave out" to phase 3**, when the IR and the policy are stable.

## Phase notes

### Phase 0

- Claim the name on crates.io, PyPI, the npm scope and a domain; run the trademark check.
- Fix what is expensive to change later: config file name, environment prefix, telemetry namespace, lint suppression comment, error taxonomy, exit codes, reserved verbs, stable `command.id` and `param.id`.
- Write the constitution (ten rules, each with a proving test) and the first ADRs: core-owned pipeline, exposure and facets, ports, TUI component model, manifest and fast path.

### Phase 1a

- IR v0 with JSON Schema and validator; manifest from day one.
- Pipeline as pure functions; CLI frontend; minimal ASGI; minimal in-process worker; TUI as tree assertions with no renderer.
- Slicer v0 and `explain --profile`.
- Conformance runner, first goldens, one example app.

### Phase 1b

- Every declaration: parameters, effects, `requires`, `expose`, triggers, streaming, loaders, renderers, middleware, policy and confirmation, idempotency, events, workflow step graph, screens and components, telemetry block.
- Lint families F, X, S, H, D, R, C, P and B as data.
- Three example apps: CRUD, streaming, and a wrapper around another CLI.
- Negative scenarios per profile.
- Three-face review: the same commands sketched in Rust macros and TypeScript, with a table of what each face can express.
- No packaged release from the prototype.

### Phase 2

- Migrate in this order: IR crate, parser and help, policy and errors, settings, renderers, lint engine, DI and loaders with the Host SPI, HTTP framing, then the TUI runtime and the ports.
- Keep the prototype as the differential oracle.
- Fast path from the embedded manifest.
- `abi3` wheel, console script and launcher on a narrow platform matrix at first.
- Toolchain in Rust: `manifest`, `routes`, `lint`, `check`, `explain`, `doctor`.
- The TypeScript slice uses the runtime builder; the transformer decision comes from the spike.

**Phase 3**, in three parallel tracks:

- **Build**: `build --profile`, per-profile manifests and artefacts, contract hash, lint family B, negative conformance.
- **Worker**: the seven ports with SQLite and Postgres adapters; outbox, inbox and journal migrations; CloudEvents envelope; SSE resume; workflows as data with the in-process journaled runner; schedule emission; dead-letter verbs; one engine driver as optional.
- **TUI and HTTP**: node schema in the core, ratatui runtime, standard widgets, shell, `HeadlessTUI` goldens, Python component registry, canvas and Rich runs; OpenAPI 3.2.1, AsyncAPI 3.1.0, MCP 2026-07-28, Agent Skill, typed client, harness, confirmation tokens; OpenTelemetry adapter with redaction canary.

## Spikes in phase 1

| Spike | Question | Timebox | Output |
| --- | --- | --- | --- |
| TypeScript IR | Transformer, runtime builder, or both? | 1 week | ADR and fixtures |
| PyO3 bridge | Tokio and asyncio without blocking; shutdown and cancellation; overhead | 1 week | ADR and benchmark |
| Workflow driver | Does a step graph run as a generic driver on Temporal or Restate, with approvals and replay? | 1–2 weeks | ADR and demo |
| ratatui tree | Retained tree over ratatui; frame cost at 200×60; Python round-trip | 1 week | ADR and benchmark |
| Astro and wasm | Core as wasm in workerd behind Hono; IR codegen in `astro:config:setup` | 1 week | ADR and demo |
| Slicer | Per-profile manifests; `--help` without imports | 3 days | Measurements |

## First 30 days

- **Week 1**: name decision and claims; repository skeleton; constitution; ADRs 001–004.
- **Week 2**: IR v0, CLI parser for one command, manifest, conformance runner with ten scenarios.
- **Week 3**: minimal HTTP, minimal worker, slicer v0, one example app, first goldens.
- **Week 4**: start the spikes; open the DX journal.

## v1.0

The first stable release is the Python face on the Rust core:

- IR v1 and the Python API frozen; the conformance suite published as the contract.
- Profiles `cli`, `tui`, `server`, `worker`, `local` and `ux` buildable, with matching artefacts.
- SQLite and Postgres adapters for the ports; the in-process workflow runner.
- REST, SSE and WebSocket with OpenAPI 3.2.1, AsyncAPI 3.1.0 and MCP 2026-07-28.
- Core TUI renderer with the standard widgets and the Python component registry.
- OpenTelemetry adapter.
- `lint`, `check`, `build`, `dev`, `manifest`, `routes`, `explain`, `doctor`.
- Generated command reference, three example apps, migration guides from argparse, Click and Typer.

Not in v1.0: the Rust and TypeScript faces (v1.1 and v1.2), Astro, further queue adapters, native TUI backends, plugins, signing and cross-compilation.

## If time is short

Cut in this order:

1. TypeScript face and Astro.
2. Engine drivers; keep the in-process runner and Postgres.
3. MCP, harness and typed client.
4. Native TUI backends.
5. Signing, SBOM and the cross-compilation matrix.
6. Plugins.

Never cut: IR stability, the conformance suite and goldens, the slicer, the redaction canary, policy and confirmation, differential testing.

## Risks

| Risk | Mitigation | Phase |
| --- | --- | --- |
| IR drifts Python-shaped | three-face review, thin slices in the phase 2 gate, freeze policy | 1b, 2 |
| Async bridge problems (the open pyo3-async-runtimes shutdown issue) | spike; isolate behind the Host SPI; fall back to Python-owned async stages | 1b, 2 |
| TypeScript IR generation is fragile | builder fallback; fixtures for supported and rejected constructs | 1b, 5 |
| Scope explosion | cut list; gates instead of dates; one face to v1.0 | all |
| TUI is less rich than Textual | Rich bridge; TUI as a library; optional backend later | 3 |
| Engines differ in semantics | capability probing; port conformance suite; refuse rather than downgrade | 3, 6 |
| Prototype becomes the product | no packaging from the prototype; timebox | 1 |
| Packaging matrix | start narrow; `abi3`; automate release CI early | 2 |

## Sources

- doc-12 — clifacet review and feature proposals
- doc-16 — Development plan: prototype first, then port
