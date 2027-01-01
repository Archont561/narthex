---
id: TASK-90
title: Add changelog and 0.1 to 0.2 migration guide
status: Done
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

Done. Grounded in decision-27 and decision-28 and the M6 release-readiness
record; no new design.

- **AC #1** -- `CHANGELOG.md` (repo root) records the 0.2.0 change set at the
  user level: the Rust core behind PyO3, the native-extension requirement, the
  preserved Python API and commands-only scope, and a `0.1.0` entry. It follows
  Keep a Changelog so the release workflow can append per-release entries.
- **AC #2** -- `docs/src/content/docs/how-to/migrate-0.1-to-0.2.mdx` states the
  architectural change (the core moves from Python into the `crates/` Rust
  workspace behind PyO3; Python keeps reflection, CLI wiring, and I/O), what a
  0.1 user must do to upgrade (reinstall the distributions for the native
  extension, reinstall editable checkouts, re-run `narthex check`, drop any
  reliance on Python-only engine internals), and what is preserved (the Python
  public API, one-declaration-many-surfaces, the commands-only scope, the IR
  contract). It cites decision-27 and decision-28.
- **AC #3** -- the guide is linked from the README `Status` section and the
  docs index, and the CHANGELOG is linked from the README and the docs index.
- **AC #4** -- the guide's claims match the actual 0.2.0 surface: the preserved
  Python names match `packages/narthex`'s public exports, and the shared/owned
  behavior is described per the `conformance/feature-matrix.json`. It does not
  claim release completion M6 has not signed off: the guide and changelog frame
  0.2.0 as the development line and note the M6 release-readiness work is still
  open. The new docs pass `rumdl` and their links resolve; the docs gates run
  in CI.
