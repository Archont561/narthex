---
id: doc-10
title: Transports and capabilities
type: specification
created_date: '2026-12-03T22:58:46Z'
updated_date: '2026-12-03T23:25:50Z'
---

# Transports and capabilities

A transport is anything that can start an invocation. The framework splits the idea into three parts so that new transports stay small. Reconstructed from the design discussion; it was not written to a file at the time.

## 1. The split

| Part | Question | Examples |
| --- | --- | --- |
| Trigger | What starts the work? | human, process, schedule, file watch, webhook, queue, agent, remote |
| Channel | How do bytes move? | argv and stdio, TTY, HTTP, SSE, WebSocket, MCP stdio or Streamable HTTP, Unix socket or named pipe, NDJSON filter, queue, gRPC |
| Presentation | How is it shown? | renderer and interaction policy |

The CLI is one trigger (human) on one channel (argv and stdio). HTTP is a trigger (remote) on a channel (HTTP). A queue consumer is a trigger (queue) on a channel (queue).

## 2. The transport contract

Each transport:

1. builds an `Invocation` (command id, input, transport, principal, confirmation, idempotency key, render request);
2. implements a `Sink` for runtime events (`Item`, `Progress`, `Prompt`, `Diagnostic`, `Done`);
3. declares `Capabilities`;
4. extracts context from the channel and injects it into the invocation;
5. maps the span name and kind.

## 3. Capabilities

```rust
pub struct Capabilities {
    pub can_prompt: bool,
    pub can_stream: bool,
    pub can_progress: bool,
    pub can_cancel: bool,
    pub bidirectional: bool,
    pub at_least_once: bool,
    pub has_principal: bool,
    pub confirmation_modes: Vec<ConfirmationMode>,
    pub telemetry: bool,
}
```

The interaction policy resolves each interaction against these. A refusal is a typed error, never a silent downgrade.

## 4. Candidate transports beyond CLI, TUI, HTTP, SSE and WebSocket

| Transport | Trigger | Channel | Notes |
| --- | --- | --- | --- |
| MCP | agent | stdio or Streamable HTTP | tools, elicitation, tasks, `subscriptions/listen` |
| stdio NDJSON | process | stdin and stdout | a machine-readable pipe filter |
| batch | process | files | reads a list of invocations, writes results |
| REPL | human | TTY | interactive shell over the command tree |
| daemon | human or process | Unix socket or named pipe | long-lived local process |
| remote CLI | human | HTTP | the same grammar against a server |
| webhook and queue | webhook, queue | HTTP, queue | at-least-once, idempotent |
| schedule and file watch | schedule, file watch | timer, inotify | cron and file events as triggers |
| chat | human | chat platform | a bot that maps messages to commands |
| web form | human | HTTP | schema-driven forms from the IR |
| gRPC | remote | gRPC | typed service-to-service calls |

The dev subterminal (`narthex dev --cli`, doc-15 §5.5) is a shell that hosts the CLI transport with the app's CLI injected; in daemon mode the injected shim speaks the daemon transport over a Unix socket. The REPL row is the complementary narthex-owned prompt: it can ship later as an ordinary command, `myapp repl`, rather than as a dev mode.

## 5. Open question

Is `Capabilities` part of the runtime, part of the transport, or a small vocabulary between them? The working answer is a small vocabulary between them, owned by the interaction policy.

## Sources

- doc-14 — Python authoring, with an HTTP surface
- doc-17 — Ontology map
