---
id: decision-19
title: OpenTelemetry-compatible observability
date: '2026-12-03T22:58:33Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Operators already have tracing, logging and metrics stacks. A private telemetry format would be unusable.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Emit OpenTelemetry traces, logs and metrics following the CLI, HTTP, messaging and GenAI conventions. Framework attributes live under narthex.*. Span events are replaced by log records. One sensitive flag on a parameter drives redaction everywhere. telemetry.error_policy=failure_class records the failure kind. Telemetry is off unless an exporter is configured.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The narthex.* namespace is fixed before publishing. Development-status conventions are pinned by version and opt-in. A canary test asserts that secrets never reach spans.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
A custom event format. Always-on telemetry.
<!-- SECTION:ALTERNATIVES:END -->
