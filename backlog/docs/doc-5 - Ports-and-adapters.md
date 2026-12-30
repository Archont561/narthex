---
id: doc-5
title: Ports and adapters
type: specification
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T22:58:45Z'
---

# Ports and adapters

The rule: own the contract, rent the durability. The framework keeps ids, envelopes, step graphs and a handful of ports; retries, ordering, timers, history, locks and storage stay in systems that already do them well. "Local mode" uses the framework's native in-process implementation, so app code stays the same.

An adapter wraps an external API or process, such as an HTTP service or a CLI subprocess using stdio. Native renderers and codecs are framework implementation, not adapters.

## 1. What you do not build

| Capability | Who owns it |
| --- | --- |
| Retries, backoff, redelivery, visibility timeouts | queue or engine |
| Dead-letter and replay | queue DLQ |
| Delayed and scheduled delivery | queue delay, platform scheduler, engine timers |
| Ordering | partition key, FIFO group, virtual object, workflow id |
| Deduplication | idempotency key plus inbox, or the broker's own |
| Durable history, timers, signals, compensation | workflow engine |
| Leader election and locks | advisory locks, leases with fencing, single-writer objects |
| Replayable event log | Kafka, JetStream, or a journal table |
| Large payloads | object storage with claim-check |
| Metrics, logs and trace storage | OTLP collector |

## 2. Seven ports

- **`TaskQueue`**: submit by command id, reserve, settle (ack, nack, defer, dead-letter).
- **`EventBus`**: publish and subscribe by event type.
- **`Scheduler`**: cron and one-shot timers; usually a queue or engine feature.
- **`WorkflowEngine`**: start, signal, query, cancel.
- **`Journal`**: append-only facts with offsets, for the event tail, approvals and SSE resume.
- **`BlobStore`**: claim-check for oversized payloads.
- **`Lease`**: singleton jobs and leader election.

```rust
pub trait TaskQueue: Send + Sync {
    fn caps(&self) -> QueueCaps;   // max_bytes, max_delay, ordering, dedupe_window, priority, batch
    async fn submit(&self, msg: TaskMessage, opts: SubmitOpts) -> Result<Receipt>;
    async fn reserve(&self, spec: ReserveSpec) -> Result<Lease>;               // the adapter owns the loop
    async fn settle(&self, lease: &Lease, outcome: Outcome) -> Result<()>;     // ack | nack | defer | dead
}

pub trait WorkflowEngine: Send + Sync {
    fn caps(&self) -> EngineCaps;  // timers, signals, queries, child runs, compensation, versioning
    async fn start(&self, name: &str, version: u32, input: Value, opts: StartOpts) -> Result<RunId>;
    async fn signal(&self, run: &RunId, name: &str, payload: Value) -> Result<()>;
    async fn query(&self, run: &RunId, q: &str) -> Result<Value>;
    async fn cancel(&self, run: &RunId, reason: &str) -> Result<()>;
}
```

Each adapter reports `caps()`, and a declaration that needs more is refused at startup rather than downgraded. The framework's own worker loop is its native in-process implementation; adapters wrap external engines such as Celery, BullMQ or arq.

```toml
[profiles.worker]
facets = ["worker"]
wiring = { queue = "pgmq", journal = "postgres", engine = "temporal", blobs = "s3" }
```

## 3. What to plug in

### Queues and buses

| System | Gives you | Watch out for |
| --- | --- | --- |
| Postgres: pgmq, or plain `FOR UPDATE SKIP LOCKED` | enqueue in the same transaction as your data, no new infrastructure; pgmq 1.13 has delayed delivery, FIFO groups, headers, archive and a grouped-head poll | polling holds connections; partition queue tables for retention |
| SQLite | the same pattern for local mode | single writer |
| Redis Streams, BullMQ, arq, Dramatiq, Celery | familiar, per-language | no durable workflow semantics; Celery is Python only |
| RabbitMQ | routing, delayed-exchange plugin, dead-letter exchanges | no replayable log |
| Kafka, Redpanda | partitioned ordering and replay at scale | no per-message delay; heavy to operate |
| NATS JetStream | streams, KV and object store in one binary; server-side delayed and cron scheduling since 2.12 and 2.14 | smaller ecosystem |
| SQS, SNS, EventBridge | managed delay, visibility timeout, DLQ redrive, FIFO dedupe, scheduler | payload and delay limits |
| Cloudflare Queues | 128 KB messages, `delaySeconds` up to 24 h, 100 retries, DLQ, retention up to 14 days | at-least-once; no ordering |
| Cloud Tasks, Pub/Sub | targeted delivery, schedules, ordering keys | |
| QStash | push over HTTP to any URL; retries, DLQ with replay, delays up to a year, cron with time zones, flow control | your handler must be an HTTP endpoint; response-time limits |
| Svix, Hookdeck | outbound webhook delivery, signing, retries, replay | not a general queue |

### Task and workflow runners

| Engine | Model | SDKs that matter here | Notes |
| --- | --- | --- | --- |
| Temporal | deterministic workflow code replayed from history | Go, Java, Python, TS, .NET, PHP, Ruby, Rust (GA September 2026) | Standalone Activities give durable jobs without writing a workflow |
| Restate | your code as an HTTP service; the server journals and calls back | TS, Java/Kotlin, Python, Go, Rust | one binary, HTTP or Kafka ingress, virtual objects give a single writer per key, no native cron (durable timers instead), 70 retries then pause, server under BSL 1.1 and SDKs MIT |
| DBOS | durable functions as a library on Postgres | Python, TS, Go, Java | no separate server; cross-language through a shared system database; no Rust |
| Hatchet | task-centric orchestration on Postgres | Python, TS, Go, Ruby | queues, retries, cron, events, rate limits, `WaitForEvent`; self-host or cloud; no Rust |
| Inngest | steps over an HTTP endpoint you already serve | TS, Python, Go | serverless-friendly; signing key; 4 MB request limit |
| Trigger.dev | long-running TS tasks with checkpointed waits | TS and JS only | Python only as scripts; no Rust |
| Cloudflare Workflows | `step.do`, `sleep`, `waitForEvent` | TS | edge; 1 MiB step payloads; step-count limits |
| AWS Step Functions | ASL JSON | none | generate the state machine from the step graph |

### Storage

| Need | Use |
| --- | --- |
| Journal, event tail, SSE resume | Postgres or SQLite table; Kafka, JetStream or Redis Streams where retention is replay |
| Inbox and dedupe | unique index in Postgres or SQLite; conditional put in DynamoDB or D1; `SET NX` in Redis |
| Domain state | your own database through your own providers |
| Blobs | S3, R2, GCS, MinIO |
| Per-key coordination | Postgres advisory locks; Restate virtual objects; Temporal workflow ids; Cloudflare Durable Objects |
| Schedules | `pg_cron`, Kubernetes CronJob, EventBridge Scheduler, Cloud Tasks, Cron Triggers, QStash, engine schedules |
| Telemetry | OTLP collector |

## 4. Workflows without writing a runner

- Declare a workflow as **data**: a step graph in the IR (sequence, parallel, condition, retry, timer, approval, compensation, child).
- Ship **one generic driver per engine**. It walks the graph using only that engine's primitives, and each step is an activity that calls `Host::call(command.id, input)`.
- The engine owns history, retries, timers, signals and queries.
- Two shapes: **in-process** (driver and handlers in one worker, which needs an SDK for the app's language) or **sidecar** (one driver service calls back over HTTP, which works for any language).
- **Approvals** are engine signals or awakeables; the framework's journal records the request so the TUI, harness and CLI can show and answer it.
- **Escape hatch**: a workflow marked engine-native is written in the engine's SDK, and the IR keeps only its name and input schema.

The cost is the number of drivers: Temporal and Restate cover all three of your languages, while DBOS and Hatchet have no Rust SDK, so Rust would use the sidecar or another engine.

## 5. Queues without writing a broker

```json
{ "specversion": "1.0", "type": "narthex.command.users.cleanup", "source": "myapp/ux",
  "id": "01J…", "time": "2026-12-03T10:15:00Z",
  "data": { "command": "users.cleanup", "version": 3, "input": { "older_than": "30d" } },
  "narthexidempotencykey": "…", "narthexprincipal": "user:ada", "traceparent": "00-…" }
```

- **Producer**: `ctx.enqueue(...)` and `ctx.emit(...)` validate input against the IR schema before sending. The same trigger declaration gives the UX build the producer and the worker build the consumer.
- **Consumer**: `core.invoke(Invocation { transport: Worker, … })`, the same handler as CLI and HTTP.
- **Retry classification** from the closed failure set: validation, policy, conflict and cancelled are not retried; timeout, dependency and unavailable are; internal is retried a few times, then dead-lettered.
- **Atomicity**: an outbox helper writes the domain row and the message in one transaction, and a relay publishes. Restate and DBOS make this unnecessary.
- **Ordering**: `ordering = { key = "user_id" }` maps to a partition key, FIFO group, virtual object or workflow id; adapters without ordering refuse.
- **Size**: above the adapter's `max_bytes` the payload goes to object storage and the envelope carries a claim reference.
- **Poison messages**: the broker's DLQ holds them, and `narthex dlq list|replay` is an ops verb.
- **Tracing**: `traceparent` in headers, with producer and consumer spans linked per the OTel messaging conventions.

## 6. Storage without writing a store

The framework keeps three tables of its own, each behind a port with SQL adapters for Postgres and SQLite:

- **`outbox`**: messages waiting to be published;
- **`inbox`**: consumed idempotency keys and their results;
- **`journal`**: facts, approvals and offsets for the event tail and SSE resume.

Migrations ship with the framework and run through an ops verb. Domain state never goes in these tables. When an engine is in use, its history is the run log and the journal shrinks to facts and approvals.

## 7. Defaults ladder

| Stage | Queue | State and journal | Locks | Schedules | Workflows |
| --- | --- | --- | --- | --- | --- |
| Local, dev, single user | in-process | SQLite | SQLite transaction | in-process timer | journaled step runner in-process |
| One database | `pgmq` or `SKIP LOCKED` | Postgres | advisory locks | `pg_cron` | DBOS, or the same step runner on Postgres |
| Managed | Cloudflare Queues, SQS, Cloud Tasks, QStash | D1, DynamoDB, Postgres | Durable Objects, conditional writes | platform scheduler | Cloudflare Workflows, Step Functions, Inngest |
| Serious workflows | Temporal or Restate | engine history | engine | engine timers and schedules | engine |

Emit schedules rather than running them: `narthex schedules --format cf-cron|k8s|eventbridge|pg-cron|temporal|qstash`.

## 8. What is left to write

- Envelope build and validation at both ends, idempotency-key derivation, retry classification, drain on shutdown, trace propagation: a few hundred lines of core.
- One adapter per system, roughly 200–500 lines each.
- One in-process journaled step runner for local mode: the only runner you write, and only so that local mode needs nothing installed.
- A port conformance suite run against every adapter: redelivery after a crash, delay, ordering, dedupe, dead-letter and replay, claim-check, trace link, graceful drain.

## 9. Decisions

1. First adapters: SQLite, Postgres/pgmq, Temporal, Restate — or add Cloudflare for the TypeScript face first?
2. Workflows as data with a generic driver (recommended) or per-engine code generation?
3. In-process driver by default, sidecar as the fallback for engines without an SDK?
4. Does the framework ship migrations for its three tables? Recommended: yes.
5. Bridges for Celery, BullMQ and arq: v1 or later?

## Sources checked on 2026-12-03

- Temporal Rust SDK GA: <https://temporal.io/blog/build-durable-applications-rust-temporal-rust-sdk-now-generally-available>
- Temporal changelog (Standalone Activities): <https://temporal.io/changelog>
- Restate key concepts: <https://docs.restate.dev/foundations/key-concepts>
- Restate, Temporal and DBOS comparison: <https://revisit.tech/blog/durable-execution-in-2026-revisit-temporal-restate-and-dbos-before-you-hand-roll-retries-sagas-and-cron-jobs/>
- DBOS cross-language interaction: <https://docs.dbos.dev/explanations/portable-workflows>
- Hatchet: <https://github.com/hatchet-dev/hatchet>
- Inngest serve functions: <https://www.inngest.com/docs/durable-execution/deploying-functions/serve>
- Trigger.dev: <https://trigger.dev/llms-full.txt>
- Cloudflare Queues limits: <https://developers.cloudflare.com/queues/platform/limits/>
- pgmq: <https://github.com/pgmq/pgmq>
- NATS JetStream scheduling: <https://www.synadia.com/blog/delayed-message-scheduling-nats-jetstream>
- QStash and serverless queues compared: <https://upstash.com/blog/serverless-background-jobs-and-message-queues-every-major-option-in-2026>
