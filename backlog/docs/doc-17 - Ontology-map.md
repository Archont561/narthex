---
id: doc-17
title: Ontology map
type: specification
created_date: '2026-12-03T23:04:31Z'
updated_date: '2026-12-03T23:19:17Z'
---

# Ontology map

> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

What vocabularies a framework like this contains, who owns each one, and how they map onto each other. Derived from the five design notes (doc-12 to doc-16), plus the transports and observability answers; external vocabularies checked on 2026-12-03. The framework is called `narthex`.

---

## 0. What "ontology" means here

An **ontology** is a bounded vocabulary for one domain: its concepts, the relations between them, the artefact that is authoritative for it, and how fast it may change. A **mapping** is the set of crosswalks between those vocabularies:

- the same thing under different names (synonyms across surfaces);
- the same word meaning different things (homonyms across domains);
- the relations between domains (compiles, binds, adapts, projects, derives, constrains, observes, encodes, propagates, governs);
- the boundaries that must not be crossed.

This is not an OWL/RDF ontology. The same content can be serialised as YAML, JSON or Turtle for tooling; §10 sketches that.

Things that look like separate ontologies but are not:

- **The manifest** is a projection of the IR for the fast path, not a second model.
- **The three faces** are one authoring vocabulary in three syntaxes, by design.
- **Telemetry** observes execution; it declares nothing about the application.
- **The toolchain** operates on the IR; it is not a model of the application.

---

## 1. The map

```text
1  AUTHORING       O1 authoring (Python · Rust · TypeScript)
                     │ compiles_to
2  CANONICAL       O2 types & schema · O3 IR ──derives──► manifest
                     │ binds                 │ projects, derives
3  RUNTIME         O4 invocation · O5 DI & lifecycle · O6 interaction
                   O7 policy & identity · O12 configuration · O13 failure
                     ▲ adapts (Invocation · Sink · Capabilities)
4  EXPOSURE        O8 transport & delivery · O9 CLI · O10 HTTP · O11 agent
                     │ observes
5  OBSERVABILITY   O14 OpenTelemetry  (+ audit · journal)

6  OPERATIONS      O15 toolchain · build · packaging   constrains 1–3, derives artefacts
                   O16 conformance · governance        constrains 2–4, governs all
7  EXTERNAL        OTel · OpenAPI · AsyncAPI · OpenCLI · MCP · Agent Skills ·
                   JSON Schema · W3C Trace Context · RFC 9457 · POSIX · SARIF ·
                   SPDX/CycloneDX                        aligned_with 2, 4, 5, 6
```

Sixteen ontologies in seven groups. Each entry gives the question it answers, its core terms, the artefact that is authoritative, the external vocabulary it aligns to, and its rate of change.

### Group 1 — Authoring

**O1 Authoring** — *How does a developer declare a command?*

- Terms: `App`, `command`, group / `_scope`, `Context`, `Option`, `Argument`, `Depends`, `Secret`, `Http`, `effects`, `requires`, `http=`, `renderer=`, `deprecated`, `idempotent`, `provider`, `scope`, `loader`, `renderer`, `middleware`, `Plan`.
- Authority: each face. Python decorators with `inspect.signature` and `get_type_hints`; Rust proc macros (`syn` + `darling`); the TypeScript transformer with a builder fallback.
- Aligns to: the host type systems (`Annotated` / PEP 593, Rust attributes, TypeScript types).
- Change rate: ergonomics. Frozen at the end of phase 1. The vocabulary is identical across faces even where the spelling differs.

### Group 2 — Canonical

**O2 Types and schema** — *What is a value?*

- Terms: scalar and container types, `Path`, `datetime`, `Secret[T]`, `AsyncIterator[T]`, `Page[T]`, `Plan[T]`; constraints (`ge`, `le`, `pattern`, `choices`, `exists`); default; nullability; arity; codec (`schema`, `decode`, `encode`); media type.
- Authority: the IR type representation and its validator.
- Aligns to: JSON Schema 2020-12; the OpenAPI schema dialect; OpenCLI `acceptedValues` and `arity`.
- Change rate: versioned with the IR.

**O3 IR and manifest** — *What is the framework's model of the application?* **The hub.**

- Terms: `ir` version; `Command{path, summary, effects, renderer, params[], loaders[], middleware[], secret_params[], deprecated, http{}}`; `Param{name, kind: option | argument | inject, type, default, key, scope}`; `http{expose, style, method, path, status, params, stream, security, cache}`; manifest; IR hash; drift.
- Authority: the `<name>-ir` crate and its JSON Schema. The manifest is the IR for the whole tree, emitted at build time and embedded in the launcher.
- Aligns to: nothing external directly. Everything external is a projection of it.
- Change rate: semver; changed only by ADR; three-face review before the freeze.

### Group 3 — Runtime

**O4 Invocation** — *What happens when a command runs?*

- Terms: `Invocation{command, input, transport, principal, confirmation, idempotency_key, render}`; `Event{Item, Progress, Prompt, Diagnostic, Done}`; `Sink`; `Host{call, provide, ask, telemetry}`; `Executor`; `Cx` / `Context`; pipeline stages (parse → policy → config → DI → loaders → handler → render → exit); `Capabilities`; `Cancel`; `Deadline`; `Session`; `Value` (JSON-compatible, with tagged extensions for bytes, path, uuid, datetime, decimal, secret).
- Authority: the Rust core.
- Aligns to: nothing external; observable only through conformance.
- Change rate: internal, but every change shows up in goldens.

**O5 Dependency and lifecycle** — *What exists, for how long, and who closes it?*

- Terms: provider; scope (app, group, session, invocation, request); lifetime; lazy by contract; cache; loader (cache, ttl, retry, timeout, deduplication, parallel-safe); disposer with LIFO cleanup; task group; `before_run`, `after_success`, `after_failure`; teardown order.
- Authority: the core's DI graph. Host bodies are callbacks.
- Aligns to: nothing external.
- Change rate: follows the IR.

**O6 Interaction** — *How does the command talk to a person?*

- Terms: `confirm`, `prompt`, `select`, `progress`, `print`, `fail`, `require`, `resolve`; `Question` / `Answer`; confirmation modes (pre-authorised flag, token, interactive prompt, interactive component, policy-allowed); confirmation token (HMAC over command, input hash, principal and expiry); `Policy.resolve(request, capabilities)` → plan or refusal; `Capabilities{can_prompt, can_stream, can_progress, can_cancel, bidirectional, at_least_once, has_principal, confirmation_modes}`.
- Authority: the core's interaction policy. The decision table is conformance-tested.
- Aligns to: TTY prompts; HTTP `409` with `X-Confirm`; WebSocket prompt frames; MCP elicitation. In MCP 2026-07-28 that is Multi Round-Trip Requests: the server answers `resultType: "input_required"` with `inputRequests` and a `requestState`, and the client retries the original call with `inputResponses`. `requestState` is the same idea as narthex's stateless confirmation token.
- Change rate: the decision table is normative.

**O7 Policy, identity and effects** — *Who is asking, what may they do, and what does the command touch?*

- Terms: principal and its sources (profile or keyring, headers, peer credentials, message claims, HMAC signature); `Secret[T]` with `expose()`; provenance `Origin{name, source, secret}` with no value field; effect classes (`read`, `write`, `destructive`); `requires`; decision (allow, refuse, confirm); refusal as a typed error; dry-run `Plan`, `ActionLog`, `--check`; audit record (command, principal, transport, provenance, result code — never values); trust boundary.
- Authority: the policy engine and the audit sink.
- Aligns to: OAuth 2.1 with RFC 9207 issuer validation and client metadata documents (MCP's direction); mTLS; Unix peer credentials; HMAC.
- Change rate: effect classes and the decision table are normative.

**O12 Configuration** — *Where does a value come from, and which source won?*

- Terms: layer (defaults → manifest → profile → file → env → flags → runtime); precedence; source; profile; key; provenance or citation; secret reference; validation; `ctx.env`; `ctx.config`; `ctx.paths`.
- Authority: the config resolver.
- Aligns to: XDG Base Directory; TOML, YAML and JSON; dotenv.
- Change rate: precedence is a spec.

**O13 Failure** — *What went wrong, and how is it said in each language?*

- Terms: `Failure{kind, code, message, hint, details, retryable, cause}`; the closed kind set; exit code; HTTP status; the shared error body; JSON-RPC error; MCP `isError`; span status and `error.type`; log severity; `request_id`; traceback only under `--debug`.
- Authority: the core failure taxonomy.
- Aligns to: sysexits; HTTP status codes; RFC 9457; JSON-RPC 2.0; the OTel "recording errors" guidance.
- Change rate: the kind set is closed; the mapping table is normative.

### Group 4 — Exposure

**O8 Transport and delivery** — *What starts an invocation, and how do events flow?*

- Sub-vocabularies:
  - **trigger**: human, process, schedule, file watch, webhook, queue, agent, remote;
  - **channel**: argv and stdio, TTY, HTTP, SSE, WebSocket, MCP stdio or Streamable HTTP, Unix socket or named pipe, NDJSON filter, queue, gRPC;
  - **presentation**: renderer and interaction;
  - **framing and delivery**: item, frame, cursor, backpressure, input-stream format (jsonl, csv, lines, bytes), idempotency key, dedupe window, retry, at-least-once.
- SPI contract: each transport builds an `Invocation`, implements a `Sink`, declares `Capabilities`, extracts and injects context, and maps span name and kind.
- Authority: the transport SPI and its adapters.
- Aligns to: HTTP, SSE, WebSocket (RFC 6455), JSON-RPC 2.0, NDJSON, MCP transports.
- Change rate: the SPI is public; adapters ship with the framework.

**O9 CLI and terminal** — *How does it look and behave in a shell?*

- Terms: argv; subcommand path; option (short, negatable, recursive or global, hidden, deprecated); positional argument; help; completion (static from the manifest, dynamic through the host); man page; TTY detection; colour; width; pager; stream discipline (stdout is data, stderr is diagnostics); exit code; signals; locale; table-query flags (`--format`, `--json`, `--fields`, `--sort`, `--filter`, `--limit`, `--all`); policy flags (`--dry-run`, `--check`, `--yes`, `--profile`, `--config`); diagnostics flags (`--verbose`, `--quiet`, `--debug`); reserved built-ins.
- Authority: the CLI adapter, the renderer registry and the launcher.
- Aligns to: POSIX.1-2024; sysexits; clig.dev; bash, zsh and fish completion; OpenCLI 0.1 (draft) as the machine-readable CLI contract.
- Change rate: grammar and help layout are specs, versioned with the IR.

**O10 HTTP and API** — *How does the same command look as an API?*

- Terms: method; route template; parameter binding (path, query, header, body); `rpc` and `rest` styles; status; content negotiation (`?format=`, `Accept`, `406`, `Vary`); renderer media types; `Page[T]` with cursor and `Link`; idempotency (`Idempotency-Key`, `Idempotent-Replayed`); caching (`Cache-Control`, `ETag`, `If-None-Match`, `304`); deprecation (`Deprecation`, `Sunset`); `requires` and security schemes; rate limits; body-size limits; deadlines; SSE framing (`data:`, `event:`, `id:`, `Last-Event-ID`, keep-alives, `event: error`); WebSocket frames (`item`, `progress`, `prompt`, `error`, `done`, `answer`, `cancel`); the shared error body.
- Authority: the HTTP adapter and the document generators.
- Aligns to: RFC 9110; RFC 9457; OpenAPI 3.2.1; AsyncAPI 3.1.0; JSON Schema 2020-12; SSE; RFC 6455.
- Change rate: the documents are derived contracts; drift fails the build.

**O11 Agent** — *How does an agent see and call it?*

- Terms: tool, resource, prompt, elicitation, tasks (now an extension), skill; `tools/list`, `tools/call`; `CallToolResult{content, structuredContent, isError}`; tool annotations such as `readOnlyHint` and `destructiveHint`; `_meta`; protocol version; `server/discover`; Multi Round-Trip Requests; `Mcp-Method` and `Mcp-Name` headers; `ttlMs` and `cacheScope`; `subscriptions/listen`; agent policy (`--agent`: non-interactive, JSON, no colour, deterministic, no telemetry, bounded timeout); the result envelope; effects classification.
- Authority: the MCP adapter and the skill generator.
- Aligns to: MCP 2026-07-28 (stateless; roots, sampling and logging deprecated; twelve-month deprecation window; next revision targeted 2027-03-30); Agent Skills (`SKILL.md`); OTel GenAI and MCP conventions v0.1.0; `AGENTS.md` as a convention.
- Change rate: MCP moves quickly; pin the protocol version.

### Group 5 — Observability

**O14 Observability** — *What did the run look like from outside?*

- Terms: resource (`service.name`, `service.version`, `schema.url`, `deployment.environment.name`); span (name, kind, attributes, status, links; events are being replaced by log records); log record (severity, event name, `exception.*`); metric (instrument, unit, temporality, exemplar); context (`traceparent`, `tracestate`, `baggage`, and the environment carriers `TRACEPARENT`, `TRACESTATE`, `BAGGAGE`); sampler; processor; exporter; flush deadline; semantic-convention version; the `narthex.*` namespace; redaction; the `Telemetry` port; `Host::telemetry`; modes (core, host, off); `telemetry.error_policy`; the activation rule.
- Authority: the telemetry port and the OTel adapter.
- Aligns to: OTel spec 1.63.0; semantic conventions 1.45.0 (CLI, process, HTTP, messaging); GenAI and MCP conventions v0.1.0; W3C Trace Context and Baggage; OTLP.
- Change rate: `narthex.*` is versioned; Development-status conventions are tagged and opt-in.

### Group 6 — Operations

**O15 Toolchain, build and packaging** — *How is the application checked, built and shipped?*

- Terms: `narthex` commands (`new`, `add`, `dev`, `lint`, `check`, `build`, `manifest`, `routes`, `deps`, `explain`, `openapi`, `asyncapi`, `test`, `bench`, `docs`, `upgrade`, `lsp`, `doctor`); rule (id, family F/X/S/H/D/R/C/P/K/O, severity, fix, suppression, `deny`); drift; build pipeline (resolve → validate → emit manifest → native → assemble → finish → record); target triple; artifact (launcher, wheel, addon, bundle); `dist/build-manifest.json`; SBOM; signature; reproducibility (`SOURCE_DATE_EPOCH`, `--locked`); dev playground, interface diff, mocks, record and replay; package (wheel, crate, npm package); console script; launcher; embedded manifest; `abi3` and `abi3t`; `.node` addon with platform packages and WASI fallback; single-file executables (Bun `--compile`, Node SEA); relocatable CPython directory; MSRV; lockfile; version pin; project-environment dispatch.
- Authority: the `narthex` CLI, its Rust core and the per-language entry points.
- Aligns to: SARIF 2.1.0; LSP; cargo, maturin, `napi build`, Bun, postject; CycloneDX and SPDX; Sigstore and cosign; PyPA, crates.io, npm, Node-API.
- Change rate: rules are versioned with the framework; packaging follows the ecosystems.

**O16 Conformance and governance** — *How do we know it does what the specs say, and what may change?*

- Terms: scenario (id, command, transports, argv, HTTP method and path, expected exit, status, data, stdout, stderr); fixture; golden file (deterministic: fixed width, frozen time, seeded identifiers, no locale formatting); differential diff with the prototype as oracle; contract test; parity harness (`Parity`, `ScriptedPrompter`, `HeadlessTUI`, `McpClient`); property invariants; canary (`assert_never_leaks`); inertness (`assert_inert`, `assert_dry_run_is_inert`); telemetry goldens; volatile masks; ADR; design rule with a proving test; three-face review; DX journal; phase gates; semver; IR schema version; telemetry schema version; external vocabulary versions; API prefix (`/v1`); deprecation (`deprecated`, `removed_in`); breaking change; support matrix; OTel stability levels.
- Authority: the conformance suite and the repository's ADRs.
- Aligns to: SemVer 2.0; OTel document-status levels; MCP's feature lifecycle.
- Change rate: a golden changes only by ADR.

### Group 7 — External

Not narthex's ontologies, but the vocabularies the others must align to. See §7.

---

## 2. How they relate

### 2.1 Ten relation types

| Relation | Meaning | Example |
|---|---|---|
| `compiles_to` | a face turns declarations into IR | `@command` → `Command` |
| `binds` | an IR node becomes a runtime object or lookup key | `params[kind=inject].key` → provider lookup |
| `adapts` | a transport turns native input into `Invocation`, `Sink` and `Capabilities` | HTTP request → `Invocation` |
| `projects` | one identity is re-expressed in another vocabulary | `Command` → OpenAPI operation, OpenCLI command, MCP tool, completion node, man section, span name |
| `derives` | an artefact is computed from another and can drift | IR → manifest, OpenAPI, skill, goldens, build manifest |
| `constrains` | rules limit what may be declared or done | lint rules, policy, conformance, ADRs |
| `observes` | execution leaves evidence in another vocabulary | invocation → spans, logs, metrics, audit, journal |
| `encodes` | one concept is translated into another's code system | `Failure.kind` → exit code, status, `error.type` |
| `propagates` | a context crosses a boundary | trace context via environment, headers or `_meta`; cancellation; session |
| `governs` | versions and change rules apply | semver, deprecation windows, goldens by ADR |

### 2.2 The graph

```text
O1 authoring ──compiles_to──► O3 IR ──derives──► manifest
O2 types ─────defines───────► O3 IR params, schemas, codecs
O3 IR ────────binds─────────► O4 invocation ──observes──► O14 observability
O3 IR ────────projects──────► O9 CLI · O10 HTTP · O11 agent · O14 telemetry schema
O3 IR ────────derives────────► OpenAPI · AsyncAPI · OpenCLI · skill · completions
                               · man pages · help · JSON Schema · goldens
O8 transport ─adapts────────► O4 invocation          (Invocation · Sink · Capabilities)
O8 transport ─speaks────────► O9 · O10 · O11         (a transport also uses a surface vocabulary)
O6 interaction ◄─invoked_by── O4 invocation           (ctx.confirm → policy → transport primitive)
O7 policy ────constrains────► O4 · O6 · O8
O12 config ───binds─────────► O3 params · O4 settings
O13 failure ──encodes───────► O9 exit · O10 status · O11 isError · O14 error.type
H7 contexts ──propagate─────► across O8 transports
O15 toolchain ─constrains───► O1 · O3 · O4           (lint, check)
O15 build ────derives────────► artefacts               (from O3 + toolchain)
O16 conformance ─constrains─► O3 · O4 · every projection
O16 governance ─governs─────► everything
external ────aligned_with───► O2 · O9 · O10 · O11 · O14 · O15
```

### 2.3 Where the mapping is lossy

- **OpenCLI 0.1 has no output model**: no `--format`, no renderers, no streams. narthex's representation vocabulary has no OpenCLI projection; put it in `metadata` or keep it narthex-only.
- **OpenCLI `interactive` is a static boolean**; narthex's interaction depends on capabilities. The projection can only say "may require input".
- **OpenCLI array order is normative**, so the IR's parameter and subcommand order must be stable.
- **OpenAPI cannot describe WebSockets**; AsyncAPI 3.1 covers them, with an `x-websocket` pointer back to the OpenAPI document.
- **MCP 2026-07-28 has no protocol session**, so narthex's DI session scope cannot be implied by the transport. State lives in a handle the caller passes back.
- **MCP form-mode elicitation must not collect passwords, keys or tokens**, so a `Secret` parameter can never be elicited in form mode. It must be pre-supplied, or use URL mode.
- **OTel's MCP conventions still define `mcp.session.id`**; under MCP 2026-07-28 there is no session, so narthex must not emit it for stateless traffic.
- **Exit codes and status codes are different code systems** with different cardinalities; `Failure.kind` is the only place they meet.
- **The OTel CLI convention is Development** and allows `process.command_args` only with sanitisation. narthex can sanitise from the IR; a generic wrapper cannot.
- **Span events are being deprecated**, so anything narthex would have recorded as an event is a log record.

---

## 3. Hub concepts

Ten things that exist in nearly every ontology under different names. Each needs one stable identity in the IR; everything else is a projection of it.

| Hub | Canonical | Identity key | Cardinality | On rename |
|---|---|---|---|---|
| H1 unit of work | `Command` | `command.id` | 1 CLI path plus aliases; 1..N HTTP operations; 1 tool; 1 root span per invocation | breaking in every projection |
| H2 input | `Param` | `param.id` | 1 flag; 1 HTTP binding; 1 schema property; 1 tool argument | breaking on the surfaces that expose it |
| H3 output | return type + renderer | return schema | 1 data model; N representations | representation-only if the data is unchanged |
| H4 outcome | `Failure.kind` | kind + code | 1 exit; 1 status; 1 `error.type`; N codes per kind | breaking for scripts and clients |
| H5 actor | `Principal` | principal id, never exported by default | N sources → 1 per invocation | — |
| H6 permission | `effects` + `requires` | effect-class set | 1 declaration → per-surface enforcement | policy change |
| H7 contexts | eight kinds | one id per kind | 1 per invocation, except session | carrier-specific |
| H8 dependency | `Dependency` | `key` + scope | 1 provider per key per scope | breaking for providers |
| H9 artefact | app + IR hash | name, version, hash | 1 app → N packages and targets | version bump |
| H10 contract | versioned documents | document version | 1 IR → N contracts | drift-checked |

### H1 The unit of work

| Ontology | Term |
|---|---|
| Authoring | `@command` function, `#[command]`, transformer-annotated function |
| IR | `Command{path, summary, effects, renderer, params, http}` |
| CLI | subcommand path; OpenCLI `Command Object`; completion node; man section |
| HTTP | route plus method; OpenAPI `operation` and `operationId` |
| Agent | MCP tool (`tools/call`, `gen_ai.tool.name`); skill section; prompt |
| Queue / batch | message type or destination; one invocation line |
| Runtime | `Invocation.command` |
| Observability | root span name; `narthex.command.path`; metric label |
| Toolchain | lint target; manifest entry; `narthex routes` row; interface-diff line |
| Conformance | scenario `command:` |
| Policy | the subject of `effects` and `requires` |

One stable id (`users.list`), separate from display names and aliases. OpenAPI `operationId`, the OpenCLI path, the MCP tool name and the span name should all derive from it. A rename then changes the CLI surface, the `operationId`, the tool name, span names, metric labels and goldens at once. That is the price of one declaration serving every surface, and the reason ids must be stable.

### H2 The input

| Ontology | Term |
|---|---|
| Authoring | parameter with `Option` / `Argument` / `Depends` / `Secret` / `Http` |
| IR | `Param{name, kind, type, default, key, scope}`; `secret_params` |
| Types | JSON Schema property; `acceptedValues`; `arity` |
| CLI | flag, positional, environment variable |
| HTTP | path segment, query, header, body field; OpenAPI `parameter` or `requestBody` property |
| Agent | tool `inputSchema` property; elicitation field (never for secrets) |
| Config | key in file or profile; `Origin` in provenance |
| Observability | sanitised `process.command_args`; `narthex.args` names |
| Conformance | scenario input map |

One `sensitive` flag in the IR drives help redaction, "never in a query string", OpenAPI `format: password` / `writeOnly`, "not elicitable in MCP form mode", provenance without values, and telemetry redaction.

### H3 The output

| Ontology | Term |
|---|---|
| Authoring | return annotation: `list[User]`, `AsyncIterator[Event]`, `Page[T]`, `Plan[T]` |
| IR | `renderer`; `http.stream` |
| CLI | stdout bytes in `--format` (`table`, `json`, `csv`, `jsonl`) |
| HTTP | response body and media type; OpenAPI response schema; `itemSchema` for streams |
| Agent | `CallToolResult.content` and `structuredContent`; progress notifications |
| Runtime | `Event::Item` into the `Sink` |
| Observability | `narthex.output.format`; bytes written |
| Conformance | golden stdout and data |

The data is the same on every surface; only the representation changes. That is what parity tests assert.

### H4 The outcome

The canonical failure set, with the mapping the Python note already fixes plus the additions the observability answer needs. Exit codes and statuses are existing decisions; the rest are proposals.

| `Failure.kind` | Exit | HTTP | Agent | Span status (`exit_code` policy) | `error.type` | Log severity | Retryable |
|---|---|---|---|---|---|---|---|
| usage | 2 | 400 | `isError` | Error | `usage` | WARN | no |
| validation | 2 | 422 | `isError` | Error | `validation` | WARN | no |
| auth | 3 | 401 / 403 | `isError` | Error | `auth` | WARN | no |
| `not_found` | 4 | 404 | `isError` | Error | `not_found` | WARN | no |
| conflict | 5 | 409 | `isError` | Error | `conflict` | WARN | no |
| `confirmation_required` | 5 | 409 + token | `resultType: input_required` — a question, not an error | Unset | `confirmation_required` | INFO | yes, with token or answer |
| `rate_limited` | 6 | 429 + `Retry-After` | `isError` | Error | `rate_limited` | WARN | yes, after backoff |
| cancelled | 130 | 499 | cancellation | Unset | `cancelled` | INFO | yes |
| timeout *(new)* | 7 | 504 | `isError` | Error | `timeout` | ERROR | maybe |
| dependency *(new)* | 8 | 502 / 503 | `isError` | Error | `dependency` | ERROR | maybe |
| internal | 1 | 500 | `isError` | Error | `internal` | ERROR | no |

- The Python note calls the last row `execution`. `internal` is proposed so the kind matches HTTP and OTel vocabulary; pick one name.
- `telemetry.error_policy = failure_class` leaves `auth`, `not_found`, `conflict`, `rate_limited`, `confirmation_required` and `cancelled` unset, the way HTTP conventions leave 4xx unset.
- JSON-RPC codes are deliberately absent: MCP 2026-07-28 repartitioned protocol and tool errors, and the mapping should be written against that text.
- sysexits offers an alternative numbering (64 usage, 69 unavailable, 70 software, 75 temporary failure). The framework's small category codes are easier to keep collision-free, which lint rule C006 already checks.

### H5 The actor

| Surface | Source of the principal |
|---|---|
| CLI | OS user, shell profile, `--profile` |
| HTTP | `Authorization` (API key, OAuth 2.1, mTLS), `requires` |
| Daemon | Unix socket peer credentials |
| Queue / webhook | message claims, HMAC signature |
| MCP | client identity in `_meta`; OAuth with issuer validation |
| Observability | `narthex.principal.kind`; `enduser.id` only by opt-in |
| Audit | the principal field of the record |

A missing principal is a capability (`has_principal = false`), not an error, and is never inferred from the transport name.

### H6 The permission

One declaration, enforced per surface.

| Ontology | Term |
|---|---|
| Authoring | `effects="destructive"`, `requires="admin"` |
| IR | `effects`; `http.security` |
| Policy | decision (allow, refuse, confirm); confirmation mode |
| Transport | `Capabilities.confirmation_modes`; `can_prompt` |
| CLI | `--yes`, `--dry-run`, `--check` |
| HTTP | safe or unsafe method; `X-Confirm`; token |
| Agent | tool annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`) |
| Plan | `Plan` steps, `ActionLog`; `--check` exits 2 when changes are pending |
| Observability | `narthex.effects`, `narthex.confirmation.mode`, `narthex.dry_run` |
| Lint | S002, S003, S004 |

### H7 The contexts

Eight contexts that must stay distinct. Each has carriers per transport, and the transport SPI declares which it extracts and injects.

| Context | Canonical | Carriers |
|---|---|---|
| trace | `traceparent`, `tracestate`, `baggage` | `TRACEPARENT` and friends in the environment; HTTP headers; MCP `params._meta`; queue attributes; an NDJSON field |
| cancellation | `Cancel` / `ctx.cancel` | SIGINT, SIGTERM; client disconnect; WebSocket close frame; MCP cancellation |
| deadline | `Deadline` | `--timeout`; HTTP request deadline; queue visibility timeout |
| session | DI session scope | REPL, daemon and TUI sessions; MCP has none at protocol level in 2026-07-28 |
| idempotency | `idempotency_key` | `--idempotency-key`; `Idempotency-Key`; message id |
| request | `request_id` | `X-Request-Id`; generated on the CLI; carried in the error body |
| resume | journal entry; `requestState` | journal file; MCP MRTR state |
| principal | `Principal` | see H5 |

### H8 The dependency

| Ontology | Term |
|---|---|
| Authoring | `Depends()`, `@scope.provide`, `@loader` |
| IR | `params[kind=inject]{key, scope}`; `loaders[]` |
| Runtime | `Host::provide` → value plus optional disposer; LIFO cleanup |
| Lifecycle | scope; lazy by contract; cache |
| Observability | `narthex.provide {provider}` and `narthex.loader {name}` spans; cache hit or miss |
| Toolchain | `narthex deps --why T`; rules D001–D006 |
| Conformance | DI scope and cleanup-order scenarios; `assert_inert` |

### H9 The identity of the artefact

| Ontology | Term |
|---|---|
| Authoring | `App(name, version)` |
| IR | `ir` version; IR hash |
| Build | `dist/build-manifest.json`; artifact hashes; SBOM; signature |
| Packaging | package name on PyPI, npm or crates.io; wheel, addon or binary; launcher with embedded manifest |
| CLI | executable name; reserved command names (R005) |
| HTTP | `/v1` prefix; OpenAPI `info.version` |
| Agent | MCP server name and version; skill `name` |
| Observability | `service.name`, `service.version`, `schema.url` |
| Versioning | semver; support matrix; MSRV and ABI |

The IR hash ties a build to the exact interface it exposes; a change in the hash is an interface change.

### H10 The contract

| Contract | Artefact | Drift check |
|---|---|---|
| IR | JSON Schema | `narthex check` (C001, `manifest-or-stale`) and `narthex manifest --check` |
| CLI | OpenCLI 0.1 document *(new)* | `narthex opencli --check` |
| HTTP | OpenAPI 3.2.1 | C002 |
| Streams | AsyncAPI 3.1.0 | *(new)* |
| Agent | MCP tool list; `SKILL.md` | `write-skill --check` |
| Shell | completions; man pages | goldens |
| Telemetry | `narthex.*` attribute schema; semconv pin | telemetry goldens |
| Behaviour | conformance goldens | ADR |

Every contract is a pure function of the IR, so drift is a build error rather than a maintenance task.

---

## 4. Homonyms

The same word meaning different things. The IR and the code use the canonical name; everything else is qualified.

| Word | Meaning 1 | Meaning 2 | Meaning 3 | Canonical |
|---|---|---|---|---|
| scope | DI lifetime | OAuth scope (`requires`) | OTel instrumentation scope | `di.scope`, `auth.scope`, `otel.scope` |
| context | `Context` / `Cx` handle | OTel trace and baggage context | configuration profile context | `Cx`, `TraceContext`, `Profile` |
| event | log-based event (OTel) | SSE `event:` field | stream item / `Event` enum | `LogEvent`, `SseEvent`, `StreamItem` |
| session | DI session scope | MCP session (removed in 2026-07-28) | REPL, daemon or TUI session | `SessionScope`, `ReplSession` |
| resource | HTTP resource path | OTel `Resource` | MCP resource (URI) | `Route`, `OtelResource`, `McpResource` |
| provider | DI provider | OTel TracerProvider / LoggerProvider | identity provider or issuer | `Provider`, `TracerProvider`, `Issuer` |
| tool | MCP tool | the `narthex` CLI | cargo, maturin, `napi build` | `McpTool`, `NarthexCli`, `BuildTool` |
| manifest | IR manifest for the fast path | `dist/build-manifest.json` | web app manifest | `IrManifest`, `BuildManifest` |
| **plan** | policy result: mode and frontend | dry-run value: steps plus deferred work | — | `InteractionPlan` (policy) vs `Plan` (dry run) |
| sink | runtime `Sink` for events | telemetry exporter | audit destination | `EventSink`, `OtlpExporter`, `AuditSink` |
| host | `Host` SPI (language bridge) | HTTP `Host` header, `server.address` | OS host name | `HostBridge`, `ServerAddress`, `HostName` |
| capability | transport `Capabilities` | permission or scope | MCP `clientCapabilities` | `TransportCapabilities`, `Permission`, `McpCapabilities` |
| mode | interaction mode (interactive, TUI) | telemetry mode (core, host, off) | build profile | `InteractionMode`, `TelemetryMode`, `BuildProfile` |
| profile | configuration profile (`--profile prod`) | build profile (release) | — | `ConfigProfile`, `BuildProfile` |
| loader | data loader with cache policy | module loader | napi loader script | `Loader`, `ModuleLoader`, `AddonLoader` |
| check | `--check` plan diff (exit 2) | `narthex check` (lint, drift, contracts) | `manifest --check` | `PlanCheck`, `NarthexCheck`, `DriftCheck` |
| token | confirmation token | access token | idempotency key | `ConfirmToken`, `AccessToken`, `IdempotencyKey` |
| stream | streaming command | SSE stream | stdout stream | `StreamCommand`, `SseStream`, `Stdout` |
| schema | JSON Schema | IR schema | OTel schema URL | `JsonSchema`, `IrSchema`, `SchemaUrl` |
| version | app version | IR version | semconv, MCP or OpenAPI version | qualified: `app.version`, `ir.version` |
| channel | transport channel | AsyncAPI channel | — | `Channel`, `AsyncApiChannel` |

The `plan` collision is real: the clifacet review uses `Plan` for both the policy result (`Plan(mode, frontend)`) and the dry-run value (`Plan(steps, work)`). Rename the policy result.

---

## 5. Synonyms

The same thing under different names.

| IR (canonical) | Authoring | CLI | HTTP | Agent | Observability | OpenCLI 0.1 |
|---|---|---|---|---|---|---|
| `Command` | `@command` | subcommand | operation, route | tool | root span | `Command Object` |
| `Param` (option) | `Option` | flag | query or body parameter | tool argument | redacted attribute | `Option Object` |
| `Param` (argument) | `Argument` | positional | path segment | tool argument | — | `Argument Object` |
| dependency | `Depends` | — | — | — | `narthex.provide` span | — |
| renderer | `@renderer` | `--format` | `Accept`, media type | `structuredContent` | `narthex.output.format` | *(absent)* |
| middleware | `@middleware` | — | ASGI middleware | — | `narthex.middleware` span | — |
| failure | `NarthexError` | exit code | status, error body | `isError` | span status, `error.type` | `ExitCode Object` |
| principal | `ctx.auth` | OS user, profile | `Authorization` | client identity | `narthex.principal.kind` | — |
| effects | `effects=` | `--dry-run`, `--yes` | safe method, `X-Confirm` | tool annotations | `narthex.effects` | — |
| cache | `Cache(ttl)` | in-process | `Cache-Control`, `ETag` | `ttlMs`, `cacheScope` | loader span hit or miss | — |
| deprecation | `deprecated=` | stderr warning | `Deprecation`, `Sunset` | tool-list metadata | — | — |
| idempotency | `idempotent=True` | `--idempotency-key` | `Idempotency-Key` | — | — | — |
| stream | `AsyncIterator[T]` | `--format jsonl` | SSE, `itemSchema` | progress notifications | log records | — |

---

## 6. Boundaries that must not be crossed

1. **Transport ≠ capability.** Policy resolves against `Capabilities`, never against transport names.
2. **Declaration ≠ execution ≠ observation.** The IR is not the runtime; the runtime is not the trace; a golden is not a spec.
3. **Data ≠ diagnostics ≠ telemetry.** stdout, stderr and OTLP are three channels; none carries another's content.
4. **CLI semantics ≠ HTTP semantics.** Exit codes and status codes are separate code systems; they meet only in `Failure`.
5. **Authoring ergonomics ≠ canonical IR.** The IR stays language-neutral; conveniences stay in the faces.
6. **narthex vocabulary ≠ external vocabulary.** Align and pin; do not fork OTel semantic conventions, OpenAPI, MCP or OpenCLI. Development-status conventions are tagged and opt-in.
7. **Secret ≠ data.** Typed in the IR, enforced in every projection, never in telemetry, audit or provenance.
8. **Time domains stay separate.** Wall clock, monotonic duration, deadline, trace time and metric temporality.
9. **Contexts stay separate.** Trace, cancellation, deadline, session, idempotency, request id, resume, principal.
10. **Namespaces are owned.** Each ontology owns its namespace; `narthex.*` is narthex's telemetry namespace; the IR uses canonical names only.
11. **Fast path ≠ runtime.** The manifest answers without the host; anything dynamic boots the host.
12. **Capability ≠ decision.** A capability is what the transport can do; a decision is what policy allows.

---

## 7. External alignment register

Checked 2026-12-03.

| Domain | Vocabulary | Version and status | narthex artefact |
|---|---|---|---|
| Observability | OpenTelemetry spec; semantic conventions; GenAI and MCP conventions | 1.63.0; 1.45.0; 0.1.0 (Development) | telemetry adapter, `narthex.*` |
| Context | W3C Trace Context; W3C Baggage; OTel environment carriers | Recommendation; Recommendation; Stable | transport SPI |
| HTTP | OpenAPI | 3.2.1 (3.2.0 of 19 Sep 2025; no breaking changes from 3.1) | `narthex openapi` |
| Streams | AsyncAPI | 3.1.0 (31 Jan 2026; no breaking changes from 3.0) | `narthex asyncapi` |
| CLI | OpenCLI (OCS) | 0.1, draft | `narthex opencli` *(new)* |
| Agent | Model Context Protocol | 2026-07-28 (stateless; next revision targeted 2027-03-30) | MCP adapter |
| Agent | Agent Skills | `SKILL.md` format | `narthex write-skill` |
| Types | JSON Schema | 2020-12 | IR types |
| Errors | RFC 9457; sysexits; JSON-RPC 2.0 | — | failure mapping |
| Shell | POSIX.1-2024; clig.dev; shell completion conventions | — | CLI adapter |
| Configuration | XDG Base Directory | — | config resolver |
| Diagnostics | SARIF; Language Server Protocol | 2.1.0 | `narthex lint --sarif`, `narthex lsp` |
| Supply chain | CycloneDX or SPDX; Sigstore / cosign | — | `narthex build` |
| Packaging | PyPA and maturin (`abi3`, `abi3t`); crates.io; npm; Node-API; Bun; Node SEA | — | build targets |

Four things in this register change the earlier notes:

- **OpenAPI 3.2** adds `itemSchema` on the media type and names `text/event-stream` and `application/jsonl` directly. That is exactly narthex's `AsyncIterator[T]` projection. The Python note still says 3.1.
- **AsyncAPI 3.1** is current; the note says 3.0.
- **OpenCLI 0.1** is a usable machine-readable CLI contract: commands, options, arguments, arity, exit codes, `interactive`, ordered arrays. It is the CLI counterpart to OpenAPI and should be a projection of the IR, behind an experimental flag until 1.0.
- **MCP 2026-07-28** is stateless and replaces server-initiated elicitation with Multi Round-Trip Requests, so narthex's confirmation token and MCP's `requestState` are the same mechanism seen from two sides.

---

## 8. What the map asks of the design

1. **Stable ids in the IR**: `command.id` and `param.id`, separate from display names, aliases and routes.
2. **Sensitivity and telemetry annotations per parameter**: `sensitive`, and `telemetry: names | safe | full`.
3. **Effects as a set**, not a single string, if the classes grow beyond read, write and destructive.
4. **A telemetry block in the IR** for what must be static: span-name override, attribute allow-list, conventions to emit.
5. **New projections**: an OpenCLI document, `SKILL.md` and the telemetry schema, each with a drift check.
6. **Cross-ontology lint rules** (a new family, `M` for mapping, alongside the proposed `O`):
   - every projection of a command carries the same id;
   - a sensitive parameter is redacted in every projection;
   - a destructive command has a confirmation path on every transport that can reach it;
   - a `Secret` parameter is never elicitable in MCP form mode;
   - custom exit codes do not collide with framework categories;
   - `error.type` values come from the closed set.
7. **Conformance scenarios** gain `expect.telemetry`, `expect.opencli` and `expect.skill`, plus parity across projections: same data, same failure kind, same id.
8. **A glossary in the repository**, generated from this map, with the homonym table as the naming authority for code and docs.
9. **Version stamps on every projection**: IR version, semconv version, OpenAPI version, MCP protocol version, OpenCLI version.

---

## 9. Open decisions

1. Rename the policy result from `Plan` to `InteractionPlan` or `Decision`?
2. Failure kinds: `internal` or `execution`? Add `timeout` and `dependency`, and with which exit codes?
3. Is `Capabilities` part of the runtime, part of the transport, or a small ontology between them?
4. Does the IR carry telemetry declarations, or only what must be static?
5. Adopt OpenCLI now as the CLI contract (draft 0.1), or wait for 1.0?
6. MCP: target 2026-07-28 only, or also the 2025-11-25 handshake revision? Map confirmations and prompts onto MRTR.
7. Session: make the DI session scope the only "session", with MCP state carried as an explicit handle.
8. Effects: keep three classes, or expand to `fs.read`, `fs.write`, `net`, `exec`, `secret`, `audit`?
9. Do input streams belong in the IR, or only in the transport SPI?

---

## 10. Machine-readable form

If you want this for tooling (lint rules, docs generation, glossary checks), the same content serialises to YAML or JSON:

```yaml
ontologies:
  - id: authoring
    group: authoring
    owner: faces
    terms: [App, command, group, Context, Option, Argument, Depends, Secret, Http,
            effects, requires, provider, scope, loader, renderer, middleware, Plan]
    aligns_with: [python-typing, rust-attributes, typescript]
    stability: frozen-at-phase-1
  # ... fifteen more
relations:
  - { from: authoring, to: ir, type: compiles_to }
  - { from: ir, to: invocation, type: binds }
  - { from: transport, to: invocation, type: adapts }
  # ...
hubs:
  command: { ir: Command, cli: subcommand, http: operation, agent: tool, otel: root_span, opencli: Command }
  param:   { ir: Param, cli: flag, http: parameter, agent: tool_argument, opencli: Option }
homonyms:
  plan: [InteractionPlan, Plan]
  scope: [di.scope, auth.scope, otel.scope]
```

---

## Sources

Checked on 2026-12-03:

- OpenCLI Specification 0.1 (draft): <https://github.com/spectreconsole/open-cli> — [draft text](https://raw.githubusercontent.com/spectreconsole/open-cli/main/draft.md)
- OpenAPI 3.2.1: <https://spec.openapis.org/oas/latest.html> — 3.2 additions: <https://treblle.com/blog/openapi-3-2-is-here-what-actually-changes-for-api-developers>
- AsyncAPI 3.1.0: <https://github.com/asyncapi/spec>
- Model Context Protocol 2026-07-28: <https://modelcontextprotocol.io/docs/2026-07-28/learn/client-concepts> — [release post](https://blog.modelcontextprotocol.io/posts/2026-07-28/) — [changelog](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/changelog.mdx)
- Agent Skills format: <https://agentskills.io/specification>
- OpenTelemetry: [specification 1.63.0](https://github.com/open-telemetry/opentelemetry-specification); [semantic conventions 1.45.0](https://github.com/open-telemetry/semantic-conventions); [CLI spans](https://opentelemetry.io/docs/specs/semconv/cli/cli-spans/); [environment-variable carriers](https://opentelemetry.io/docs/specs/otel/context/env-carriers/); [span-event deprecation](https://opentelemetry.io/blog/2026/deprecating-span-events/); [exceptions](https://opentelemetry.io/docs/specs/semconv/exceptions/); [recording errors](https://opentelemetry.io/docs/specs/semconv/general/recording-errors/); [GenAI and MCP conventions](https://opentelemetry.io/docs/specs/semconv/registry/attributes/mcp/); [declarative configuration](https://opentelemetry.io/blog/page/4/)

Long-standing and not re-checked: JSON Schema 2020-12; W3C Trace Context and Baggage; RFC 9110; RFC 9457; RFC 6455; JSON-RPC 2.0; POSIX.1-2024; sysexits; XDG Base Directory; SARIF 2.1.0; SemVer 2.0; clig.dev; CycloneDX and SPDX; Sigstore.
