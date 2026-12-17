---
id: doc-28
title: 'What the move found: a red gate that said green'
type: other
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-10T00:00:00Z'
---

# What the move found: a red gate that said green

The migration reported **1511 passed** and this document is about why that number was
not evidence of anything, and what the gate looks like now that it is.

## The number came from an installed package

The tests that shell out -- `python -m narthex --version`, `narthex new` followed by
`pytest` in the scaffold, the MCP server in a subprocess -- were handed `PYTHONPATH` set
to the repository root. `narthex` does not live there: it lives under `src/`. They passed
because the environment that ran them had the **old tree pip-installed**, so
`import narthex` resolved to code that was not the code under test.

Ten tests, and one more that ran a subprocess with no `PYTHONPATH` at all and relied on
the ambient one. On an interpreter with nothing installed, the same tree failed 11.

This is the failure mode a green number cannot show you: the gate was testing a
different package than the one in the repository, and it looked like the best run in
weeks.

## What changed

- `tests/support.py` names `SRC = ROOT / "src"`, and every subprocess hand-off uses it.
  `ROOT` stays, because the distribution root *is* where `pyproject.toml` is.
- The gate is run with `env -u PYTHONPATH` and nothing installed, which is the only
  configuration that proves what it claims.
- The package directory carries its own `pytest.toml`, so `cd packages/narthex-py &&
  pytest` works -- and so the **sdist** works, because the tarball has no parent
  directory to read a config from.

> **Amended 2026-12-12.** The package is now `narthex/` at the root. This remains a
> record of what the earlier move found -- the config and the argument are unchanged,
> only the path moved with the package. TASK-61's title likewise keeps the old
> destination, because it is what the task asked for on the day it was written.

## Three things the gate was green about that were not true

1. **The version.** `pyproject.toml` said `0.2.0`, `__version__` said `0.1.0`, and a test
   hard-coded `0.1.0`. The package task `narthex:check-tag` checks the release tag
   against `narthex.__version__`, so a `v0.1.0` tag could have been paired with a
   `0.2.0` wheel. One number now, and the test compares the code with the manifest.

2. **The goldens.** Three `doctor` scenarios recorded the interpreter's absolute path and
   the version with `(not installed)` appended. Those are true of one machine. They are
   tagged `@environment` now and record no golden; the count of the 139 that do is
   asserted, so a scenario losing its tag is a failure rather than a quietly smaller set.
   The first attempt at this was a blanket regex over every golden, which turned
   `https://kept.test` into `https: <machine>` -- the fix for a false positive has to be
   narrower than the false positive is wide.

3. **The examples.** `testpaths` did not include them. The flat tree ran them (49 tests);
   the port dropped them without anything failing. They are back, they live inside the
   package because they ship in the sdist, and they are 49 of the 1556.

## Historical archive

The flat-tree history and stash bundles are not retained in this workspace. This copy
has no `.git` metadata and does not contain a rewritten commit history.
