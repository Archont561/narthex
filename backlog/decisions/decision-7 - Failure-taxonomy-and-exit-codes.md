---
id: decision-7
title: Failure taxonomy and exit codes
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
Scripts branch on exit codes, and goldens depend on exact wording. The taxonomy also has to map to HTTP status codes later.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Closed failure kinds with exit codes: 0 ok, 1 internal, 2 usage, 3 policy refusal, 4 not found, 5 conflict, 6 permission, 7 timeout, 8 dependency, 130 cancelled. Messages use error:, hint: and caused by: lines on stderr. Under `--format json`, the error is a JSON object on stderr. Custom exit codes must not collide with the framework categories.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The kinds and codes are fixed before the first release; changing them later is a breaking change. The same kinds map to HTTP statuses when the `http` facet exists.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
sysexits-style codes only. Free-form exit codes per command (collisions).
<!-- SECTION:ALTERNATIVES:END -->
