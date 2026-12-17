---
id: decision-15
title: Workflows as data with a generic engine driver
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Workflow engines differ in SDKs and semantics. Generating engine-specific workflow code for every language and engine multiplies the work.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
A workflow is a step graph in the IR. One generic driver per engine walks the graph with that engine's primitives and calls commands as activities. The driver runs in-process when the engine has an SDK for the app's language, or as a sidecar that calls back over HTTP. Engine-native workflows are an escape hatch.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
One driver per engine and language, or one sidecar per engine. Exotic control flow may need the escape hatch. Approvals become engine signals recorded in the journal.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Per-engine code generation from the IR. Writing workflows directly in each engine's SDK (not portable).
<!-- SECTION:ALTERNATIVES:END -->
