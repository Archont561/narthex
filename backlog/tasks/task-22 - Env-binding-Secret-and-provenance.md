---
id: TASK-22
title: Env binding, Secret and provenance
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - security
milestone: m-2
dependencies:
  - TASK-11
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 22000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Options can fall back to environment variables, secrets must never leak, and the author needs to know where each value came from.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 An option with env set falls back to the environment variable, with precedence argv > env > default
- [x] #2 A secret reaches a handler only through the places it is accepted from, and the one the framework cannot protect -- a typed flag -- is reported by the linter
- [x] #3 A secret value never appears in help, the manifest, stdout, stderr or an error message
- [x] #4 Provenance records the source of each value without recording secret values
<!-- AC:END -->

# Reconciliation

`Secret` is done (v3 §16: redacted in repr/str/format, the text and JSON codecs, the IR and help; `expose()` is the only read). **Env binding on an input does not exist** (no `Option(env=...)`), and there is **no provenance record** (`Origin`, `Source`).

# 2026-12-03: where this stands

# 1, #3 and #4 are met. #1 and #4 were task 44, now Done (`Option(env=...)`

`Origin`); #3 has been met since §16 and is pinned by `features/app/secret.feature`.

**#2 was a decision, and it is now taken** (2026-12-03). The criterion is read as "a
secret is accepted only from the places it is accepted from, and no other place echoes
it", not "argv is forbidden". Refusing `--token` would contradict
`features/app/secret.feature`, which has asserted `--json deploy s3cret` since §16, and
would break every app that types a secret today.

What makes that reading more than a loophole is the new lint rule:
`secret-on-the-command-line` reports a `Secret` input with neither `env=` nor
`prompt=`, because the only way left to supply it is typing it into a shell history and
`ps`. So the framework protects every surface it writes, and pushes authors toward
`env=` on the one it cannot. The rule is advice, not a refusal: nothing that works today
stops working.

Option 1 (refuse argv) is still available if the security posture should be stricter;
the note keeps it on record. See `tests/cli/test_linter.py::TestSecretOnTheCommandLine`
and `features/cli/secret-inputs.feature`.
