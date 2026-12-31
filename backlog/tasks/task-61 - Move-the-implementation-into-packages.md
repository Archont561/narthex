---
id: TASK-61
title: Move the implementation into packages/narthex-py
status: Done
created_date: '2026-12-10'
labels:
  - migration
milestone: m-0
dependencies: []
priority: high
type: migration
ordinal: 1000
---

# Description

`old-narthex/` holds the whole former repository at `c409a7a`: `narthex/`, `tests/`
(1578 passing), `features/`, `examples/`, `docs/`, `backlog/`, `tools/`. The target tree
expects the package at `packages/narthex-py/{src/narthex,tests,features}`.

The paths in this repository already name the destination —
`tools/python/_paths.py`, `pyproject.toml`'s `testpaths` and ruff/mypy targets — so the
copy is what moves, not the config.

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `src/narthex/`, `tests/`, `features/` live under `packages/narthex-py/`
- [x] #2 The suite passes under `pixi run -e py tools run python.test` -- **1556**, not 1578
- [x] #3 `python.goldens` passes (1556, same count)
- [x] #4 `examples/`, `docs/` and `backlog/` are placed and referenced, not left behind
- [x] #5 The `warning`-level alint rules are resolved -- see the note, which corrects this criterion
<!-- AC:END -->

# Notes

**This criterion was wrong when it was written.** It named three rules to promote and
said the promotion was the task's own acceptance test. What was actually true:

- `require-package-sources` had already been passing: `py.typed` arrived with the move.
  It is promoted, and it is green.
- `require-package-features` could not pass as written. `dir_contains` matches `require`
  as a basename glob against the *direct* children of `select`, and there is no
  recursive form (`**/*.feature` matches nothing, verified). Every feature is in a
  subdirectory, so it was red for a reason that had nothing to do with the content
  arriving. It now names the seven group directories, at `error`, with a companion rule
  that at least one of them holds a `*.feature`.
- `require-conformance` could not pass either, because `conformance/` is *empty*: the
  cross-surface contract has never been written. Promoting it would have made alint red
  and claimed a contract nobody has. It is replaced by `forbid-conformance-placeholder`,
  which states the emptiness once and says what to do when the first scenario lands.

The number in AC#2 was wrong for the same kind of reason: 1578 was the flat tree's count,
and that count included tests against a `narthex` that was *pip-installed from the old
tree*. On a clean interpreter ten of those tests could not even import the package. The
1556 is what actually runs, and it runs with nothing installed.
