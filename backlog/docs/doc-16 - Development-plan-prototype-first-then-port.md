---
id: doc-16
title: 'Development plan: prototype first, then port'
type: guide
created_date: '2026-12-03T23:04:31Z'
updated_date: '2026-12-03T23:19:17Z'
---

# Development plan: prototype first, then port

> **The second half of this plan was dropped on 2026-12-10. narthex is Python only**
> (decision-27): there is no Rust core, no `narthex-core`, no `narthex-macros` and no
> TypeScript face. Phase 1 below -- prototype first, freeze the IR and the goldens,
> treat the implementation as disposable -- is what happened, and it is still the right
> reading. Everything about porting to Rust describes a plan that will not run: read it
> as the record of what "replace the engine behind a stable contract" once meant, and as
> the shape a *second* implementation would take if anyone writes one against the IR.
> TASK-30 to TASK-42 and milestones m-3 and m-4 are Dropped for the same reason.
>
> **Update 2026-12-18: superseded by decision-28.** narthex 0.2 is Rust-based through
> PyO3; TASK-30 to TASK-42 and m-3/m-4 are reopened (ten as written, three rewritten).
> The paragraph above records the interval when the port was dropped; phase 2 below is
> live again, scoped to the portable slice behind the IR and the Host SPI.
>
> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

How to go from a pure-Python prototype to Python + Rust core, then Rust macros, then the TypeScript face — without losing what the prototype taught you.

---

## 1. The plan is right, with one reframing

Prototype first is correct: the expensive unknowns are the **shape of the IR**, the **authoring experience** and the **behavioural contracts**, and all three are cheapest to discover in Python.

But treat phase 2 as **replacing the engine behind a stable contract**, not as a rewrite from scratch:

- The prototype's durable outputs are the IR, the specs, the conformance suite and the example apps. The implementation is disposable.
- Keep the prototype afterwards as the **reference implementation and differential-testing oracle**. When the Rust core and the prototype disagree on a scenario, one of them is wrong and the goldens say which.
- Freeze the public Python API at the end of phase 1. From then on, a change needs a decision record and a codemod.

---

## 2. What to extract from the prototype

### 2.1 Design rules — the constitution

Ten rules, each with a test that proves it. If a rule has no test, it is a preference, not a rule.

| Rule | Proven by |
| --- | --- |
| The signature is the interface | the same command in three languages yields the same IR |
| Commands return data; renderers present | a renderer-less run writes nothing to stdout |
| The transport decides interaction; the renderer decides representation | parity scenarios across CLI, REST, SSE and WebSocket |
| Refuse rather than silently downgrade | the policy decision table |
| Lazy by contract | `--help` against a provider that raises on construction |
| A dry run is a value, not a flag check | `--dry-run` never calls the work closure |
| Secrets by type; provenance without values | a canary that must not appear in stdout, stderr, logs or manifest |
| stdout is data; stderr is diagnostics | stream-discipline tests, including "no ANSI when piped" |
| One IR, many faces | the three-face review (§3.4) |
| Explicit registration is reviewable | a routing snapshot test |

### 2.2 Decisions — one record each

Write these as ADRs with a *Measured* section, the way clifacet does: context, options, decision, evidence gathered while prototyping, consequences, status. The contentious ones:

1. File-system routing versus explicit registration, and the lazy-import strategy.
2. Core-owned pipeline versus host-owned pipeline.
3. IR shape, versioning, type representation, custom-type codecs.
4. Dependency injection: core-owned graph versus host-native; scopes; provider protocol.
5. Loaders: cache, retry, timeout, parallelism, deduplication — and what stays in the host.
6. Renderers: built-ins in the core, custom ones in the host, table-query options.
7. Settings precedence, provenance, profiles, secret references.
8. Interaction policy, confirmation tokens, idempotency.
9. Error taxonomy and the exit-code / status-code mapping.
10. HTTP route styles, parameter binding, SSE framing, WebSocket envelope.
11. Plugin contract: in-process entry points and external binaries.
12. The manifest and the fast path.
13. Async model and the cancellation contract.
14. Lint rule catalogue, severities, suppression policy.
15. Packaging targets and artifacts.

### 2.3 Specs — normative documents

IR (with a JSON Schema), Host SPI, CLI grammar and help layout, completion protocol, HTTP mapping, interaction policy, errors, renderers, DI and lifecycle, settings, lint rules. Each spec is versioned with the IR.

### 2.4 Conformance suite — the executable spec

Scenarios are data, so every face can run them:

```yaml
- id: users-list-defaults
  command: users.list
  transports: [cli, http]
  cli: ["users", "list"]
  http: { method: GET, path: /v1/users }
  expect:
    exit: 0
    status: 200
    data: fixtures/users-list.json
    stdout: fixtures/users-list.table.txt      # fixed width, no colour
    stderr: ""
```

Categories: grammar, validation, policy, laziness, dry-run inertness, DI scopes and cleanup order, loaders, renderers and negotiation, errors and status codes, HTTP binding, SSE framing, WebSocket envelope, confirmation, idempotency, pagination, stream discipline, determinism, secrets, manifest drift, and one positive and one negative fixture per lint rule.

Golden files are deterministic by construction: fixed terminal width, frozen time, seeded identifiers, no locale-dependent formatting. **A change to a golden file is a spec change and needs an ADR.**

### 2.5 Example apps — the acceptance cases

At least three, each a consumer of the public API:

- a CRUD app exercised through the CLI and REST;
- a streaming app exercised through the CLI, SSE and WebSocket;
- a wrapper around somebody else's CLI (the `backlog-lite` lesson).

### 2.6 DX journal

Write down what felt good and what felt awkward while it is fresh. This is the input to API changes *before* the freeze, and it is the only record of why the API looks the way it does.

---

## 3. Phase 1 — the pure-Python prototype

### 3.1 Shape

Pipeline stages as pure functions over the IR, with frontends as thin adapters:

```text
narthex_proto/
├── ir/            # dataclasses, JSON Schema, validator
├── introspect/    # signature → IR
├── parser/        # IR + argv → input
├── policy/        # mode resolution, confirmation
├── config/        # layered settings, provenance
├── di/            # graph, scopes, cleanup
├── loaders/
├── renderers/
├── frontends/     # cli.py, asgi.py
├── http/          # routing, negotiation, SSE, OpenAPI
├── lint/          # rules as data + runner
├── manifest.py
└── testing/       # conformance runner
```

Produce the manifest from day one, even though nothing needs it yet. It forces the IR to be complete and serialisable.

### 3.2 Declare everything, implement the minimum

The goal is interface discovery, so put **every declaration** in the prototype — all parameter kinds, metadata, effects, streaming, loader policies, confirmation, idempotency, renderer registration — and give each the simplest possible execution. Breadth of declaration, depth of implementation.

### 3.3 Leave out

Performance work, caching beyond the trivial case, a TUI, plugins, MCP, build and signing, multi-target packaging, free-threading, rich renderers, backpressure. None of these change the IR; all of them cost time.

### 3.4 The three-face review

Before freezing the IR, write the same command in Rust and TypeScript — as sketches, without implementations — and check that every IR concept can be expressed in all three. Keep the result as a table. A concept that one face cannot express is either wrong or needs a different representation. This is the cheapest defence against a Python-shaped IR.

### 3.5 Exit gate

- The conformance suite is green against the prototype.
- The IR has been stable for a few weeks and has survived the three-face review.
- Three example apps run through the CLI, REST, SSE and WebSocket.
- Specs and ADRs are written; the Python API is frozen.

---

## 4. Phase 2 — Python + Rust core

### 4.1 Order of migration

Move the pure, IR-driven stages first; they are easy to port and easy to verify:

1. `narthex-ir` crate (serde types, JSON Schema) and the manifest.
2. Parser, help, completions, JSON Schema and OpenAPI generation.
3. Interaction policy, errors, exit codes.
4. Settings layering and provenance.
5. Built-in renderers.
6. Lint engine, with rules kept as data.
7. DI graph and loader scheduling — the first stage that needs the Host SPI and the async bridge.
8. HTTP routing, SSE and WebSocket framing, if the Rust server is in scope; otherwise the ASGI adapter stays in Python and calls the core.

### 4.2 Strangler migration with differential testing

Keep both engines runnable during the transition. For every scenario, run the Python engine and the Rust engine and diff stdout, stderr, exit code, status, body and manifest. Divergences are bugs in one of them, and the goldens arbitrate. This is the main reason to keep the prototype alive.

### 4.3 Exit gate

- The same conformance suite passes on the Rust engine, with the Python engine retired as the default.
- Differential runs are clean across the whole suite.
- The fast path works: `--help`, `--version`, completions, `openapi.json` and usage errors answer from the manifest without starting Python, within the startup budget.
- The public Python API is unchanged; the example apps needed no edits.

---

## 5. Phase 3 — Rust macros

The IR, the specs and the suite already exist, so this phase is mostly a proc-macro crate that emits the same IR and a Host SPI implementation, plus a Rust example app.

Gate: the Rust example passes the unmodified conformance suite, and the parity harness shows byte-identical output against the Python implementation of the same command. Add compile-fail fixtures for macro mistakes, so errors point at the author's code.

---

## 6. Phase 4 — the TypeScript face

The riskiest phase goes last, as planned: a compile-time transformer that emits the IR and registration calls, the napi-rs binding, and a builder fallback for no-build runtimes.

Gate: the unmodified conformance suite passes through the napi binding; parity holds across all three faces; the transformer has fixtures for the type constructs it must support and for the ones it must reject with a clear error.

---

## 7. Risks and how to retire them

| Risk | Retirement |
| --- | --- |
| The prototype quietly becomes the product | timebox it; no packaging, no optimisation; the gate is the suite and the IR, not a date |
| The IR drifts toward Python | three-face review before the freeze; reject fields that only one face can express |
| Tests encode implementation quirks | write scenarios from the spec, not from the code; goldens change only through an ADR |
| Behaviour is under-specified (help text, error wording, exit codes) | golden files for every user-visible string; these are the hardest things to change later |
| The hard guarantees are never tested | laziness, cleanup order, cancellation and dry-run inertness each need a scenario that fails if the guarantee breaks |
| The rewrite starts before the IR is stable | the phase-1 gate; an unstable IR makes every later phase a rewrite |
| The rewrite never finishes | migrate stage by stage behind the suite; the Python engine stays the fallback until the last stage moves |

---

## 8. The one thing to protect

The golden files. They are the contract between four implementations — the prototype, the Rust core, the Rust macros and the TypeScript face — and the only thing that keeps "same behaviour" from being a claim rather than a fact. Everything else in this plan can be adjusted; the goldens should only ever change on purpose.
