---
id: doc-4
title: Build facets and profiles
type: specification
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T23:25:50Z'
---

# Build facets and profiles

One declaration per language, a build that selects hosts, and a CLI shell that is always present. "HTTP only" is therefore an ops CLI with `serve`, and "worker only" is an ops CLI with `worker`.

## 1. The model

- **Host (facet)**: a capability that needs code, dependencies and a runtime host.
- **Projection**: something derived from the IR that rides on a host and can be switched off on its own.
- **Profile**: a named set of hosts plus wiring.
- **Wiring (topology)**: which adapters the durable ports use, for example `local` (in-process bus, SQLite journal) or `split` (shared broker and database).
- **Exposure**: the set of hosts a command is available on.
- **Trigger**: what starts a worker job (queue, cron, event, workflow).
- **Contract**: the part that is never sliced; every artefact embeds its hash.

## 2. Four hosts

| Facet | Brings | Operational verbs |
| --- | --- | --- |
| `cli` | argv grammar, help, completions, terminal renderers, exit codes, inline prompts and progress | your commands as verbs |
| `tui` | full-screen app generated from the IR (command palette, schema forms, stream panes, approval inbox) plus your own screens | `tui` |
| `http` | REST, SSE, WebSocket; auth, idempotency, pagination, health | `serve`, `openapi`, `asyncapi`, `routes` |
| `worker` | queue consumers, cron, event subscriptions, workflow runner, retries, dead-letter, journal | `worker`, `run`, `replay`, `dlq` |

Projections:

- **MCP**: stdio through the CLI shell, Streamable HTTP through `http`.
- **Harness** (`/__narthex/…`), **typed client**, **OpenAPI and AsyncAPI**: need `http`.
- **Agent Skill, completions, man pages**: need `cli`.

Every build also has the shell: `--help`, `--version`, `config`, `doctor`, `manifest`, `explain`, and `invoke <command.id>` (run anything by stable id with JSON in and out, for ops and agents).

## 3. Profiles

| Profile | Facets | The artefact is | Reachable via | Deliberately absent |
| --- | --- | --- | --- | --- |
| `cli` | cli | the tool | argv | no listener; no server, TUI or broker dependencies |
| `tui` | cli, tui | tool plus full-screen app | argv, TUI | |
| `server` | http | API with an ops CLI | REST, SSE, WS, MCP | terminal renderers, prompts |
| `worker` | worker | background runner with an ops CLI | queue, cron, events, workflows | human surfaces; only a tiny probe listener |
| `cli+server` | cli, http | tool plus API | argv, REST, SSE, WS, MCP stdio | |
| `local` | cli, tui, worker | single-process workstation app | argv, TUI, in-process jobs | broker; journal is SQLite |
| `ux` | cli, tui, http | UX deployable | argv, TUI, HTTP | job runner |
| `full` | all | everything | all | |

`--target` stays orthogonal: target is where it runs, profile is what it is.

## 4. Configuration

```toml
# narthex.toml
[profiles.cli]
facets = ["cli"]

[profiles.server]
facets = ["http"]

[profiles.worker]
facets = ["worker"]
wiring = "split"          # bus + journal drivers for a shared deployment

[profiles.local]
facets = ["cli", "tui", "worker"]
wiring = "local"          # in-process bus, SQLite journal

[profiles.ux]
facets = ["cli", "tui", "http"]
wiring = "split"
```

```bash
narthex build --profile cli                  # one artefact
narthex build --profile ux,worker            # two artefacts, one IR resolution, one contract
narthex dev --profile local                  # everything in one process
narthex dev --profile ux --profile worker    # two processes, shared local journal
narthex explain users delete --profile server
```

The same facet names map onto each language's own mechanism:

| | Rust | Python | TypeScript |
| --- | --- | --- | --- |
| Switch | cargo features `narthex/{cli,tui,http,worker}` | extras `narthex[cli,tui,http,worker]` | optional peer deps, `exports` conditions |
| Slice | generated registry plus `cfg` | generated entry imports only reachable modules | generated entries, bundler tree-shaking |
| Output | one static binary per profile | wheel or zipapp with only the needed extras | `cli.js`, `server.js`, `worker.js`; on Cloudflare `fetch`, `queue`, `scheduled` |

## 5. How the slice is computed

Exposure is declared per command; capability is checked; the build never downgrades silently.

```json
{
  "id": "users.cleanup",
  "expose": ["cli", "tui", "http"],
  "requires": [],
  "triggers": [
    { "kind": "queue", "name": "user-cleanup" },
    { "kind": "cron",  "expr": "0 3 * * *" },
    { "kind": "event", "type": "user.deleted", "version": 2 }
  ]
}
```

```text
reachable(cmd, facet) =
      facet ∈ profile.facets
    ∧ facet ∈ cmd.expose
    ∧ capabilities(facet) ⊇ cmd.requires
    ∧ (facet ≠ worker ∨ cmd.triggers ≠ ∅)
```

A command needing a TTY is not mounted on HTTP; an interactive one is mounted only on the SSE or WebSocket route; a command with no trigger is not a worker job. `explain` prints the reason.

The kept set is the closure over providers, loaders, renderers, middleware and drivers. The same trigger declaration yields both sides of the split: the UX build gets the producer (`ctx.enqueue`), the worker build gets the consumer.

## 6. Slice the implementation, never the contract

- **Contract, identical in every artefact**: command and parameter ids, event schemas, queue names, workflow step schemas, journal schema version. It is hashed into each binary.
- **Slice, per profile**: mounted commands, providers, loaders, renderers, middleware, drivers.

A worker started against a journal whose contract hash differs refuses to run. That is what makes the split safe.

## 7. What `cli+server` gets beyond the sum

- OpenAPI 3.2.1 and AsyncAPI 3.1.0 with a docs UI.
- Typed clients generated from the IR.
- MCP over stdio and Streamable HTTP, plus the Agent Skill.
- The harness: schema forms, stream viewers, event tail, run timeline, approvals.
- SSE and WebSocket with `Last-Event-ID` resume.
- HTTP semantics: auth, idempotency keys, ETags, pagination, rate limits, deprecation headers, health, metrics.
- Confirmation tokens shared across surfaces: approve in the TUI or harness, then run from the CLI.

## 8. Local-only

The worker loop is a background task in the same process, the bus is in-process, and the journal is SQLite in WAL mode. Delivery semantics are the same as in the split: at-least-once, idempotent handlers, resume by offset. `daemon` detaches, and the TUI or CLI attaches over a Unix socket. `narthex dev --cli` opens a subterminal with the app's CLI injected, and `--worker` runs the local worker loop in the background of the same session (doc-15 §5.5). This is the default for development and for single-user tools.

## 9. What keeps "one codebase" honest

- **Lint family `B` (build)**:
  - `B001` command unreachable in every profile (error);
  - `B002` exposed on a facet no profile builds (info);
  - `B003` needs a capability the facet lacks (error);
  - `B004` trigger declared but no worker profile (error);
  - `B005` profile manifest drifted;
  - `B006` verb collision in this profile, such as your own `serve` when `http` is on.
- **Negative conformance per profile**: `serve` is absent in `cli`; no socket is opened; a worker never prompts.
- **Per-profile manifests**, each embedded in its launcher, so `--help` in a `server` build lists `serve` and `openapi`, not your commands.

## 10. What this changes in the plan

The slicer is an IR question, so it belongs in phase 1, not later: `expose`, `triggers`, capability `requires`, profiles, per-profile manifests, `explain --profile`. Add to the phase-1 exit gate: each example app builds and passes under `cli`, `server`, `worker` and `local`. If the prototype is monolithic, the IR will bake in that assumption and it will be expensive to remove after the freeze.

## 11. Decisions

1. **Probe listener in `worker` builds** (`/healthz`, `/readyz`, `/metrics`): include it as part of `worker`, not `http`.
2. **MCP, harness, client**: projections, not facets.
3. **TUI without `cli`**: legal; the shell remains.
4. **TUI generated from the IR by default**: yes, with custom screens as declarations.
5. **Host-verb collisions**: reserve per profile and allow the verbs to be renamed in config.

## Sources

- doc-15 — The toolchain CLI: lint, check, build, dev
