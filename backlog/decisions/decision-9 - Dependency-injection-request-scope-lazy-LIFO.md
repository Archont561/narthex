---
id: decision-9
title: 'Dependency injection: request scope, lazy, LIFO'
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Dependency injection is the main difference from argparse, Click and Typer, but a full scope hierarchy is not needed for the first CLI library.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Providers are keyed by the annotated type and may depend on Context and other providers. v0.1 has one request scope: one instance per invocation, cached by type, cleaned up in reverse order. Nothing is constructed for help, version, usage errors or manifest. A missing provider or a cycle is an error at registration.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Group and app scopes, loaders and caching come later. The laziness guarantee is a conformance scenario.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
No DI in v0.1. Full app, group and request scopes from the start.
<!-- SECTION:ALTERNATIVES:END -->
