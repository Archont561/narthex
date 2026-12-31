---
id: TASK-90
title: Add changelog and 0.1 to 0.2 migration guide
status: To Do
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - docs
  - migration
milestone: m-7
dependencies: []
documentation:
  - backlog/docs/doc-3 - Roadmap.md
  - backlog/milestones/m-6 - m6-release-readiness.md
  - backlog/decisions/decision-27 - narthex-is-Python-only-there-is-no-Rust-core.md
  - backlog/decisions/decision-28 - narthex-0.2-is-Rust-based-the-core-moves-through-PyO3.md
priority: medium
type: migration
ordinal: 75400
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The README states that the checkout is the 0.2.0 Rust-backed development line,
and the decisions record that decision-27 ("narthex is Python-only, there is no
Rust core") was reversed by decision-28 ("the core moves through PyO3"). That
is a breaking architectural change for anyone installing a released 0.1, yet
the repository has no CHANGELOG file and no migration or upgrade note anywhere
in `docs/` or the repo root. A reader moving from the Python-only 0.1 line to
the Rust-backed 0.2 line has no explicit record of what changed, what is now
required (a native extension, a supported toolchain), and what is unchanged.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add a CHANGELOG that records the 0.2.0 change set at the level a user
  needs: the Rust core behind PyO3, the native-extension requirement, and the
  per-release entries the release workflow can append to.
- [ ] #2 Add a 0.1 to 0.2 migration guide that states the architectural
  change, what a 0.1 user must do to upgrade, and what behavior is preserved,
  citing decision-27 and decision-28.
- [ ] #3 The guide and changelog are linked from the README and the docs site
  index so they are discoverable, and the docs gates stay green.
- [ ] #4 The migration guide's claims match the actual 0.2.0 surface (the
  Python public API and the conformance matrix), so it does not promise or
  forbid behavior the release does not have.
<!-- AC:END -->

# Reconciliation

Not started. This is a documentation task grounded in decisions that already
exist, not new design: decision-27 and decision-28 are the authoritative record
of the change, and M6 already records the release-readiness decisions (supported
Python range, no Python fallback, cross-platform matrix) that the migration
guide should reflect. The guide must not claim release completion that M6 has
not signed off.
