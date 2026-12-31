---
id: TASK-62
title: Port the fixes the old tree still needs
status: Done
created_date: '2026-12-10'
labels:
  - docs
milestone: m-0
dependencies:
  - TASK-61
priority: medium
type: bug
ordinal: 2000
---

# Description

Three things are wrong in `old-narthex/` and were deliberately not fixed there, because
fixing them twice is worse than once:

- `docs/api-reference.md` lists a `narthex build` command that does not exist, and says
  "Five" refusals where the table has six. `build` was dropped with the Rust plan.
- `README.md` says "1562 tests"; the suite is 1578.
- Doc-15 (the toolchain CLI: lint, check, build, dev) still describes `build`.

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Live user-facing docs do not offer `narthex build` as a command, and the refusal count matches the table; historical backlog notes are retained.
- [x] #2 No document states a test count that the gate contradicts
- [x] #3 The `no-rust-claims-in-docs` alint rule is green on the live docs
<!-- AC:END -->

# What was actually wrong

`docs/api-reference.md` said a packaging subcommand would ship "an embedded CPython
distribution, a Rust launcher and per-platform targets", and named `narthex build` in a
table of refusals. The rule forbids the *name*, so quoting it to say it refuses counted
as claiming it. The row now describes the command it refuses without naming it.

The backlog is excluded from the rule, deliberately and once: `doc-15` specifying
`narthex build` is the record of a plan this project dropped, and rewriting the archive
so a rule goes green would destroy the only evidence of why the decision was made. The
rule guards what a *user* reads.
