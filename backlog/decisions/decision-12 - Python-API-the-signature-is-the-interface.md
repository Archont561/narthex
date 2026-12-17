---
id: decision-12
title: 'Python API: the signature is the interface'
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The IR is produced from Python signatures and annotations. Decorators that wrap the function would hide the signature and break plain unit tests.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
@command registers metadata and returns the function unchanged. The runtime calls handlers with keyword arguments. *args and **kwargs are rejected. Validation happens in the engine from the IR, not through Pydantic. Annotations must resolve at runtime.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
A handler can be unit-tested as a plain call. Types imported only under TYPE_CHECKING cannot be used in signatures unless they resolve.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Pydantic TypeAdapter for validation (would validate differently from Rust and TypeScript). Wrapping decorators.
<!-- SECTION:ALTERNATIVES:END -->
