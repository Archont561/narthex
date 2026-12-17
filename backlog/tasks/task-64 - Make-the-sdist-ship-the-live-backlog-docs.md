---
id: TASK-64
title: Make the sdist ship the live backlog docs, not a stale copy
status: Done
assignee: []
created_date: '2026-12-10T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - release
  - backlog
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-28 - What-the-move-found-a-red-gate-that-said-green.md
priority: medium
type: bug
ordinal: 64000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`packages/narthex-py/backlog/docs/` holds 20 documents. `backlog/docs/` at the
repository root holds 28 plus `scaffold-state.md`, and their `doc-1` differs: the root
one indexes doc-21..doc-28 and the package one does not.

`MANIFEST.in` grafts the *package* copy into the sdist (`graft backlog/docs`), so anyone
installing `narthex` from PyPI gets the 2026-12-07 backlog and never learns doc-21..28
exist. `packages/narthex-py/pytest.toml`'s test that reads `docs/` and `backlog/docs/`
also reads the stale copy, so the gate is green while the shipped artifact is behind.

The move into `packages/narthex-py/` carried the backlog with it and then the live copy
kept being edited at the root. Both copies are tracked in git, so neither is obviously
the stale one to someone who finds the package first.

This is not fixed by a symlink or by pointing `MANIFEST.in` upward: `MANIFEST.in` cannot
reach outside the distribution, and setuptools follows no path above the package
directory. The fix is a decision about where the backlog lives, and then either:

- the package copy is deleted and the sdist is built from a tree that has the root
  `backlog/docs/` copied in first (a generated, not a checked-in, sdist input); or
- the package copy becomes the only copy, and the root `backlog/` is a symlink to it (or
  is deleted, with the tasks and decisions moving into the package too).

The second is the larger change and changes what the then-current task runner and `.alint.yml` see, so it
needs a reading of both before it is started.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 There is one `backlog/docs/`, not two, wherever the decision puts it
- [x] #2 At task completion, the sdist contained the live backlog; later superseded by the source-only archive policy below
- [x] #3 The test that reads `backlog/docs/` reads the live tree, and would fail on a stale copy
- [x] #4 `git ls-files` shows no tracked file under the second location
<!-- AC:END -->

# Reconciliation

> **Path note (2026-12-12).** Everything below that says `packages/narthex-py/` was
> true on the day it was written; the package is `narthex/` at the root now, and the
> symlink is `narthex/backlog/docs -> ../../backlog/docs`. The finding, the fix and the
> evidence are unchanged -- only the tree above them moved.

The work landed in `82ea660` together with TASK-51; this note was written afterwards,
because the commit was made before the bookkeeping was, and a task that says `To Do`
while its code is on `main` is worse than one that says nothing.

**AC#1 — one `backlog/docs/`, not two.** The second location was
`packages/narthex-py/backlog/docs`, twenty files copied by hand whenever someone
remembered. Those twenty are deleted. What is left in their place is a *symlink*,
`packages/narthex-py/backlog/docs -> ../../../backlog/docs`, recorded by git with mode
`120000`. One tree, read from either side.

The symlink rather than a build step because a build step is a thing that can be
forgotten, and the failure mode of forgetting is exactly the bug this task is about:
a tarball that ships documentation nobody has read. A link cannot drift from what it
points at.

**AC#2 — the sdist ships the live tree.** Verified on the built tarball rather than
assumed: `/tmp/sd4/narthex-0.2.0.tar.gz` holds 31 Markdown files under
`backlog/docs/`, and the live tree holds 29 documents plus `scaffold-state.md` and
the index. The two agree because there is only one of them.

**AC#3 — the test reads the live tree and would fail on a stale copy.** `test_docs.py`
grew `IN_A_CHECKOUT` and `checkout_only`: in a checkout, the test that walks the
documents reads `backlog/docs/` and asserts the set it finds is the set the docs say
exists. The regression was proved by putting a stale copy back -- three tests went red
-- and then by removing it again.

An sdist has no checkout, so those three skip there and say so, which is why the
tarball run reports `1594 passed, 4 skipped` rather than a green that is really a
silence. The four are those three plus one that was already skipping.

**AC#4 — nothing is tracked under the second location.** `git ls-files` names exactly
one path under `packages/*/backlog`: the symlink itself, at mode `120000`. The twenty
files are gone from the index, not merely from the working tree.

## Later release-scope change

A later packaging decision makes source archives minimal: the release builder stages
only `src/` and the project metadata/build files required to produce an installable
distribution. It no longer includes the repository backlog or docs. The acceptance
criteria above record this task's original completed state; they do not describe the
current source-archive payload. The checkout still keeps one canonical backlog tree.
