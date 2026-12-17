---
id: TASK-1
title: Claim package names and repository
status: In Progress
assignee: []
created_date: '2026-12-03T22:52:41Z'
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
- [ ] #2 PyPI project narthex is reserved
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
