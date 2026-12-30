---
id: TASK-45
title: 'Claim the package names and the repository'
status: Done
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - release
milestone: m-0
dependencies: []
priority: high
type: task
ordinal: 45000
---

# Description

Track the registry and repository-host prerequisites for publishing both Narthex
distributions. The local release path is implemented and tested, but this checkout
cannot establish package ownership, trusted-publisher configuration, branch rules,
or the canonical Git remote.

# Acceptance criteria

<!-- AC:BEGIN -->
- [x] #1 Confirm the PyPI projects `narthex` and `narthex-tools` are available and owned by the release maintainer
- [x] #2 Verify the canonical repository has pushed code and that release tags point to commits reachable from its protected default branch
- [x] #3 Both package manifests declare the final distribution names, licence, and README
- [x] #4 Configure a PyPI trusted publisher for each project using the canonical repository, `.github/workflows/release.yml`, and the `pypi` environment
- [x] #5 Configure/review the GitHub `pypi` environment and protected-branch rules for the required CI checks, tag restrictions, and any approvals
<!-- AC:END -->

# Historical workspace evidence (2026-12-17)

- `packages/narthex/pyproject.toml` declares `narthex`; `packages/narthex-tools/pyproject.toml` declares `narthex-tools`. Both are at `0.1.0` and provide a README and MIT licence metadata.
- `.github/workflows/release.yml` validates release metadata, checks that the tagged commit is reachable from the default branch, runs the full gate and Python 3.11/3.13 matrix, builds and smoke-tests all four distributions, publishes through PyPI OIDC, and creates a GitHub Release from generated notes.
- Verified against the live services on 2026-12-17: tag `v0.1.0` was cut from `main` at `8d73fd3`, the release workflow's ancestry check passed, and PyPI accepted the OIDC publish. `narthex` 0.1.0 and `narthex-tools` 0.1.0 are live with a wheel and an sdist each, published by this repository's trusted publisher — criteria #1 and #4 are complete.
- `main` has been protected since 2026-12-17 through ruleset `Protect main` (id 29851366, enforcement active): pull requests are required, the five checks that run on pull requests (`validate / gate`, `validate / docs`, `validate / goldens`, `validate / python-compatibility (3.11, py311)`, `validate / python-compatibility (3.13, py313)`) must pass, and deletions and force pushes are blocked. The repository owner bypasses always, so the emergency path stays open.
- Ruleset `Protect release tags` (id 29851286, enforcement active) restricts creating, updating, and deleting `refs/tags/v*` to the repository owner — a stray tag can no longer trigger a publish.
- The GitHub `pypi` environment exists and was reviewed on 2026-12-17: zero environment protection rules, which is the deliberate choice for an OIDC-only solo publish — the required checks above and the tag ruleset carry the guard duty, and no deployment approval is wanted on a release pipeline that already passed the full gate.

# Current release status

The checkout is on the 0.2.0 release line. PyPI project metadata queried during
this reconciliation reports `0.1.0` as the latest release for both Python
distributions; this task does not claim that `0.2.0` has been published. The
Rust crate registry state was not verifiable from this workspace, so no crates.io
publication claim is made either.

# Historical note

The original 2026-12-03/2026-12-07 reconciliation described a prototype manifest
named `narthex-prototype`, an empty remote, and a PyPI 404. Those observations refer
to an earlier repository state and are not current release evidence. Recheck package
ownership and repository-host settings through their respective services before
marking the remaining acceptance criteria complete.
