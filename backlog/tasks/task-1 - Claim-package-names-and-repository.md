---
id: TASK-1
title: Claim package names and repository
status: Done
assignee: []
created_date: '2026-12-03T22:52:41Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - naming
  - packaging
milestone: m-0
dependencies:
  - TASK-45
priority: high
type: chore
ordinal: 1000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
narthex is now the base name for the repository and every package, so the names must be reserved before anything is published and the monorepo must exist for the specs, the conformance suite and both libraries. github.com/Archont561/narthex returned 404 on 2026-12-03, so it still has to be created (or it is private).
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 GitHub repository Archont561/narthex exists as a monorepo with spec/, conformance/, python/, rust/, examples/ and adr/ directories
- [x] #2 PyPI project narthex is reserved
- [ ] #3 crates.io crates narthex, narthex-core and narthex-macros are reserved
- [ ] #4 A trademark search for the name Narthex in software classes 9 and 42 is done
- [ ] #5 A domain is registered, or the decision to skip one is recorded
<!-- AC:END -->

# Reconciliation

*Reconciled 2026-12-03: **blocked**, and now blocked in the file as well as in fact.*

What is known, checked against the workspace and the network:

- `pyproject.toml` names the distribution `narthex-prototype`.
- `git remote -v` is empty: three-and-a-bit commits on a local `main`, nothing pushed.
- PyPI has no `narthex` project (`https://pypi.org/pypi/narthex/json` -> 404).

All five criteria need something this workspace does not have: an account, a registry
write, or a human decision about a name. None of them can be closed by writing code.

**Why it is blocked rather than simply open.** Task 45 was split out during the
2026-12-03 reconciliation to hold exactly this work, and until now the two tasks carried
the same five names with no link between them -- so a reader could not tell which one was
the real one. Task 1 now depends on task 45: 45 does the claiming, 1 is the milestone item
that closes when it does. Two tasks for one action is the defect; this is the smallest
honest repair short of merging them, which would lose the split's reason (the milestone
view wants a name of its own).

*Reconciled 2026-12-17: the repository and the PyPI project are now real.*

Checked against the network and the release that shipped today:

- **#1** — `github.com/Archont561/narthex` exists and is public, but its layout is
  `packages/`, `backlog/`, `examples/`, `docs/`, `templates/`, not the 2026-12-03
  `spec/`-`conformance/`-`rust/` sketch. Decision 27 made narthex Python-only, so
  the `rust/` directory this criterion asks for will never exist.
- **#2** — PyPI `narthex` is claimed and live at 0.1.0 (2026-12-17), published from
  this repository by its trusted publisher. Box ticked.
- **#3** — not applicable as written: the crates.io crates it reserves belong to the
  Rust core that decision 27 dropped along with milestones m-3 and m-4.
- **#4** and **#5** — the trademark search and the domain (or a recorded decision to
  skip one) remain human decisions; neither can be closed by writing code.

Task 1 stays dependent on task 45 and still closes when 45 closes; 45 carries the
acceptance criteria that match the world as it now is.

*Closed 2026-12-17: task 45 is Done — PyPI projects live, trusted publisher proven,
`main` and the `v*` tags protected by rulesets 29851366 and 29851286. Per the design
above, task 1 closes with it. The trademark search (#4) and the domain decision (#5)
are recorded here as still-open human decisions, not forgotten work: if either ever
becomes active, it belongs in a new task.
