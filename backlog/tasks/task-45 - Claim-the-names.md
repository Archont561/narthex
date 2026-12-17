---
id: TASK-45
title: 'Claim the package names and the repository'
status: To Do
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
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
- [ ] #1 Confirm the PyPI projects `narthex` and `narthex-tools` are available and owned by the release maintainer
- [ ] #2 Verify the canonical repository has pushed code and that release tags point to commits reachable from its protected default branch
- [x] #3 Both package manifests declare the final distribution names, licence, and README
- [ ] #4 Configure a PyPI trusted publisher for each project using the canonical repository, `.github/workflows/release.yml`, and the `pypi` environment
- [ ] #5 Configure/review the GitHub `pypi` environment and protected-branch rules for the required CI checks, tag restrictions, and any approvals
<!-- AC:END -->

# Current workspace evidence

- `packages/narthex/pyproject.toml` declares `narthex`; `packages/narthex-tools/pyproject.toml` declares `narthex-tools`. Both are at `0.1.0` and provide a README and MIT licence metadata.
- `.github/workflows/release.yml` validates release metadata, checks that the tagged commit is reachable from the default branch, runs the full gate and Python 3.11/3.13 matrix, builds and smoke-tests all four distributions, publishes through PyPI OIDC, and creates a GitHub Release from generated notes.
- No live tag workflow, GitHub Release, or PyPI upload has been attempted from this workspace. PyPI project availability and trusted-publisher records remain unverified.
- This workspace has no `.git` metadata, so the canonical remote, pushed-commit state, and branch-protection configuration cannot be inspected here. The ancestry guard is exercised by the tagged workflow in a normal GitHub checkout.

# Historical note

The original 2026-12-03/2026-12-07 reconciliation described a prototype manifest
named `narthex-prototype`, an empty remote, and a PyPI 404. Those observations refer
to an earlier repository state and are not current release evidence. Recheck package
ownership and repository-host settings through their respective services before
marking the remaining acceptance criteria complete.
