---
id: decision-8
title: Secrets and prompts
date: '2026-12-03T22:58:31Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
A secret passed on argv is visible in the process list and in shell history. A prompt that silently becomes a default when stdin is not a terminal hides errors in scripts.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
Secret parameters come from an environment variable or an interactive prompt only; passing one on argv is a usage error with a hint. Secrets never appear in help, the manifest, error messages or logs. Prompts happen only on a TTY; otherwise the command refuses with exit code 3, and --yes pre-confirms.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Scripts must pass secrets through the environment. A canary test asserts that a secret value appears in no output or manifest.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Allow --token on argv with a warning (security rule S001 rejects this). Fall back to a default when a prompt is unavailable (a silent downgrade).
<!-- SECTION:ALTERNATIVES:END -->
