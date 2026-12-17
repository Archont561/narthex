---
updated_date: '2026-12-03T23:07:02Z'
id: decision-2
title: 'v0.1 scope: a usable CLI library'
date: '2026-12-03T22:58:30Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The first libraries should be usable for real command-line tools, not only a walking skeleton, but nothing beyond the CLI is needed yet. Background: doc-12 (clifacet review and feature proposals).
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
In: app and command tree with explicit registration; typed options and arguments with defaults, choices, constraints, Secret and env binding; argv grammar; validation in the engine from the IR type system; help at every level with suggestions; commands return data rendered as table, JSON or plain with stream discipline; a closed failure taxonomy mapped to exit codes; ctx with prompts on a TTY and refusal when piped; request-scope DI with LIFO cleanup and lazy construction; middleware; async handlers with SIGINT cancellation; manifest. Out: TUI, HTTP, workers, build profiles, loaders, config files, completions, lint, telemetry, file-system routing, plugins.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The Python engine is larger than a skeleton but still disposable. Later facets need names kept free, so --dry-run, --debug, --profile, --config and the verbs help and manifest are reserved.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Walking skeleton only (faster, but not usable). Usable plus v0.2 items such as loaders, config files, completions and a lint subset (more useful, but slower to the first release).
<!-- SECTION:ALTERNATIVES:END -->
