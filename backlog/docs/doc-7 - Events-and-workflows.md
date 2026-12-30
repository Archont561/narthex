---
id: doc-7
title: Events and workflows
type: specification
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T22:58:46Z'
---

# Events and workflows

How user-defined events, their side effects and workflows fit the framework, and how they are exposed on the CLI, in the TUI and over HTTP. Reconstructed from the design discussion; it was not written to a file at the time.

## 1. Four things that must not be confused

| Thing | What it is | Lifetime |
| --- | --- | --- |
| `DomainEvent` | A declared, typed, versioned fact about the domain (`user.deleted`, version 2) | part of the contract |
| Runtime `Event` | An item in the invocation stream (`Item`, `Progress`, `Prompt`, `Diagnostic`, `Done`) | one invocation |
| Log record | A diagnostic line with severity | one process |
| SSE frame | A transport encoding of a runtime event or a journal fact | one connection |

Only `DomainEvent` is declared by the author and versioned. The others are framework internals.

## 2. Declarations

```python
@event("user.deleted", version=2)
class UserDeleted:
    user_id: int
    deleted_at: datetime

@on(UserDeleted)
async def notify(ctx: Context, event: UserDeleted) -> None:
    ...

@workflow("offboard")
async def offboard(ctx: Context, user_id: int) -> None:
    ...

# inside a command, after the work succeeded
await ctx.emit(UserDeleted(user_id=user.id, deleted_at=ctx.now()))
```

- `ctx.emit` happens after the handler succeeds. It never runs under `--dry-run`.
- The event schema is part of the contract and of the contract hash.
- Subscribers are ordinary commands with a trigger, so they can also be invoked by hand.

## 3. Delivery

- At-least-once delivery. Handlers are idempotent on the event id.
- Sinks, in order of strength: in-process, journal outbox, external broker.
- A poison event goes to a dead-letter sink; `narthex dlq` lists and replays.
- The envelope is CloudEvents-shaped; HTTP delivery is verified with Standard Webhooks headers, and `webhook-id` is the idempotency key.

## 4. Side-effect authority without a terminal

A worker has no terminal, so the interaction policy cannot prompt. The order of authority is:

1. A grant carried by the subscription (the event was authorised when it was emitted).
2. A confirmation carried in the envelope (a token minted on a UX surface).
3. An approval pause: the side effect waits in the journal until a human approves on the CLI, TUI or HTTP.
4. Refuse.

## 5. Workflows

- A workflow is a declaration: steps, retries, timers, approvals, compensation.
- The runner journals every step. The `WorkflowEngine` port has adapters for Temporal, Restate, DBOS, Inngest and Hatchet; the in-process runner is the framework's native implementation.
- One append-only journal holds events, steps and approvals.
- CLI, TUI and HTTP are views over the journal. Resume by offset is the same thing as SSE `Last-Event-ID`.

## 6. HTTP surface

| Route | Purpose |
| --- | --- |
| `POST /events/{type}` | Ingest an event: CloudEvents body, Standard Webhooks verification, `202 Accepted` |
| `GET /events` | Tail: SSE, WebSocket or polling, resumable with `Last-Event-ID` |
| `POST /workflows/{name}` | Start a run; `Idempotency-Key` required |
| `GET /runs/{id}` | Run status and timeline |
| `POST /runs/{id}/approve`, `POST /runs/{id}/cancel` | Answer an approval pause or cancel |
| `GET /asyncapi.json` | AsyncAPI 3.1.0 document |

MCP gets one tool per command plus `subscriptions/listen`.

## 7. What it adds to the ontology

- Two ontologies: the declared fact (events) and the durable process (workflows).
- A new hub: the fact.
- Two relations: `emits` and `triggers`.
- Lint family `E`: undeclared event types, missing idempotency, a subscriber with effects but no authority path, an event emitted under `--dry-run`.

## 8. Phases

1. In-process: emit and handle in one process.
2. Journal and daemon: outbox, SQLite journal, a local daemon.
3. Watch and TUI: live tail, approval inbox.
4. Workflows and HTTP: step runner, run API, AsyncAPI.
5. Engine port and brokers: adapters for external engines and brokers.

## 9. Risks

- Event schemas drift between the UX and worker builds; the contract hash catches it.
- At-least-once delivery surprises authors; idempotency is a lint rule and a conformance scenario.
- A local journal and a shared journal have different failure modes; the port conformance suite covers both.
