---
id: decision-13
title: 'Build model: four hosts and profiles'
date: '2026-12-03T22:58:32Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
One codebase per language has to produce a CLI, a TUI, an HTTP server and a worker, in any combination, with the option of building only some of them.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Four hosts: `cli`, `tui`, `http` and `worker`. MCP, harness, typed client, Agent Skill, completions and man pages are projections that ride on a host. Profiles name a set of hosts and their wiring. The CLI shell is always present, so an `http`-only build is an ops CLI with `serve`. A slicer prunes commands and their dependencies per profile. Every artefact embeds the same contract hash; only the implementation is sliced.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The slicer, exposure, triggers and capability requirements are IR concerns and belong in phase 1. Lint family B and negative conformance scenarios keep profiles honest.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
One artefact with runtime feature flags (larger binaries, hidden code paths). Separate declarations per surface.
<!-- SECTION:ALTERNATIVES:END -->
