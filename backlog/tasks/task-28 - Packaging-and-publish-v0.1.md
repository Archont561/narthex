---
id: TASK-28
title: Packaging and publish v0.1
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T22:58:49Z'
labels:
  - packaging
milestone: m-2
dependencies:
  - TASK-27
priority: high
type: chore
ordinal: 28000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The first release has to be installable with no compiled parts, and an app that uses none
of the optional features has to run on that install. The three heavy packages -- Jinja2 for
templates, Rich for laying text out, MCP for serving an app to an agent -- are extras, not
requirements; a missing one is reported as the extra that carries it, and only where it is
actually used.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 pip install narthex needs no compiled parts: the only required dependency is the pure-Python `typing_extensions`, on 3.11 and 3.12 only, because `TypeVar(..., default=...)` is stdlib from 3.13
- [x] #2 A plain app -- commands, records, `--json` -- runs with none of the extras installed; without Rich, `PlainOutput` lays text out itself and loses only decoration
- [x] #3 A feature whose extra is absent fails where it is used, naming the extra (`pip install narthex[rich]`), not at import time
- [x] #4 A console script is generated from the entry point
- [x] #5 The package metadata, licence and README are complete
- [x] #6 narthex 0.1.0 is published to PyPI
<!-- AC:END -->

# Current release status

The v0.1.0 publication criterion above is historical and is complete; see TASK-45
for the registry evidence. The checkout and current release line are now 0.2.0.
This task does not claim that 0.2.0 has been published, and its original Python
3.11/3.12 compatibility wording is not the current CI matrix (which covers 3.11
and 3.13).

# Reconciliation

The original #1 asked for Python 3.10+ and no dependencies at all, and that conflicted with
the code. Settled on contact:

- **3.11, not 3.10.** The code uses `X | Y` at runtime and `match`; 3.10 would be a rewrite for
  an interpreter with eight months left. `requires-python = ">=3.11"` stands.
- **One dependency, not zero.** `typing.TypeVar(..., default=...)` -- how `App` and `Command`
  carry their context type -- is stdlib only from 3.13. Rather than raise the floor to 3.13 and
  cut off two years of interpreters, `typing-extensions` is required on 3.11 and 3.12 and only
  there. It is pure Python, so it keeps "no compiled parts".
- **"No dependencies" was the wrong measure.** The real requirement is that *not installing an
  extra* is survivable: that is what #2 and #3 test, and what the first draft of this task
  could not have noticed, because it assumed a packaging fix where a runtime one was needed.

What is not done: **the publish itself (#6)**, which is off-topic for the framework and
blocked on an account and a name -- filed as task 45.

# 4 was already true when this task was written up, and the backlog said otherwise: the

entry point `narthex = "narthex.cli:main"` existed and `main` was importable. A test now
imports it, because "the console script exists" is the kind of claim that rots quietly.

# 5 was not: `README.md` and `LICENSE` did not exist and `pyproject.toml` declared no

no `readme`, no licence, no author, no URLs and no classifiers. All six exist now, and
`python -m build` produces both an sdist and a wheel whose metadata carries them. Two
things the build found that no amount of reading would have:

- `license = "MIT"` (PEP 639) and the classifier `License :: OSI Approved :: MIT License`
  are mutually exclusive; setuptools refuses the build outright.
- A `[project.urls]` table inserted in the middle of `[project]` does not end it: the
  `dependencies` line that followed became a URL whose value was a list, and TOML
  accepted it.

The README's opening example is not aspirational. It was run, verbatim, from the built
wheel installed into an empty venv:

    $ greet hello                 -> Hello, world!
    $ greet hello --name Ada      -> Hello, Ada!
    $ greet --json hello --name Ada  -> "Hello, Ada!"
    $ greet nope                  -> exit 2

The install pulled exactly one package (no dependency at all on 3.13).
