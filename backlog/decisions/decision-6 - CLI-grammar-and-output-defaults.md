---
id: decision-6
title: CLI grammar and output defaults
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The parser and the default output are the most visible parts of a CLI, and two implementations must agree on them exactly.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
No abbreviations. Options and positionals may interleave. Global options are accepted anywhere. -- ends option parsing. Boolean flags use --flag and --no-flag. Repeatable options build lists. Precedence is argv, then env, then default. Default format is table on a TTY, plain when piped, and --json selects JSON. The table is borderless with aligned columns and a header rule, truncating with an ellipsis and right-aligning numbers. stdout is data, stderr is diagnostics, and there is no colour when piped or when NO_COLOR is set.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Goldens can be byte-identical across implementations. Scripts can rely on stable plain output.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
GNU-style unique-prefix abbreviations (less predictable). JSON by default when piped (less friendly to Unix tools).
<!-- SECTION:ALTERNATIVES:END -->
