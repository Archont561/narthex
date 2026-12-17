---
id: doc-9
title: Observability and OpenTelemetry
type: specification
created_date: '2026-12-03T22:58:46Z'
updated_date: '2026-12-03T23:07:15Z'
---

# Observability and OpenTelemetry

narthex emits OpenTelemetry-compatible traces, logs and metrics. It does not invent a telemetry format. Reconstructed from the design discussion; it was not written to a file at the time.

## 1. Shape of a trace

| Transport | Root span |
| --- | --- |
| CLI | `{app} {command.path}` |
| HTTP | `{method} {http.route}` |
| MCP | `tools/call {tool}` |

Child spans, in pipeline order: `parse`, `policy`, `config`, `provide`, `loader {name}`, `middleware`, `handler`, `render`, `interaction`.

## 2. Attributes

- Framework attributes live under `narthex.*`: command id, parameter names, transport, renderer, policy decision, failure kind.
- `process.command_args` follows the OTel CLI convention and is sanitised according to the app's argv mode: `names` (default), `safe` (values for non-sensitive parameters) or `full`.
- `error.type` comes from the closed failure set, so dashboards can group by it.
- Messaging spans follow the OTel messaging conventions: `PRODUCER` and `CONSUMER` spans, `messaging.operation.name`, `messaging.operation.type`, `messaging.system.name`, `messaging.destination.name`, `messaging.message.id`, and a link to the creation context.
- No `mcp.session.id` is emitted for stateless MCP traffic.

## 3. Logs and span events

Span events are being replaced by log records in OTel. narthex emits log records with an event name and severity; `exception.*` attributes carry the exception.

## 4. Redaction

One `sensitive` flag on a parameter drives redaction everywhere: help, provenance, query strings, OpenAPI (`format: password`, `writeOnly`), MCP elicitation and telemetry. A canary test asserts that a secret value never appears in stdout, stderr, logs, the manifest or any span attribute.

## 5. Error policy

`telemetry.error_policy=failure_class` records the failure kind on the span and sets the status from it; the exception and stack are attached only in `safe` and `full` modes.

## 6. Activation

- Modes: `core` (the core creates spans), `host` (the host language's SDK creates them and the core contributes attributes), `off`.
- The activation rule: telemetry is off unless an exporter endpoint is configured; a CLI run must not pay for telemetry it does not use.
- Context propagates through `traceparent`, `tracestate` and `baggage`, including the environment carriers `TRACEPARENT`, `TRACESTATE` and `BAGGAGE`, so a CLI invocation continues a trace started by a parent process.
- A flush deadline bounds shutdown.

## 7. Versions

- OTel specification 1.63.0; semantic conventions 1.45.0.
- The CLI conventions are Development status; `process.command_args` is sanitised.
- GenAI and MCP conventions v0.1.0 are Development; opt in explicitly.

## 8. What the IR must carry

Only what has to be static: a span-name override, an attribute allow-list and the conventions to emit. Everything else is derived at runtime.

## 9. Risks and unverified points

- Development-status conventions can change; pin the semantic-convention version and tag emitted attributes.
- The pairing of `tracing-opentelemetry` with the chosen `opentelemetry-rust` version was not verified.
- No evidence was found that the span status description is deprecated.
- Three OTel pages had unread tails during research; re-check before writing the spec.

## Sources checked during the design discussion

- OTel specification: <https://github.com/open-telemetry/opentelemetry-specification>
- CLI spans: <https://opentelemetry.io/docs/specs/semconv/cli/cli-spans/>
- Messaging spans: <https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/>
- SDK environment variables: <https://opentelemetry.io/docs/specs/otel/configuration/sdk-environment-variables/>
- opentelemetry-rust: <https://github.com/open-telemetry/opentelemetry-rust>
- Ontology map (doc-17): the telemetry vocabulary and the open question of whether the IR carries telemetry
