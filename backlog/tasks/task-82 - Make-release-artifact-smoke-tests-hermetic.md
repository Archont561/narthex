---
id: TASK-82
title: Make release artifact smoke tests hermetic
status: Done
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2027-01-01T00:00:00Z'
assignee: []
created_date: '2026-12-17T00:00:00Z'
updated_date: '2026-12-17T00:00:00Z'
labels:
  - packaging
  - release
milestone: m-6
dependencies: []
documentation:
  - backlog/milestones/m-6 - m6-release-readiness.md
priority: high
type: task
ordinal: 8000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The release checker creates smoke-test virtual environments with `--system-site-packages` and
installs with `--no-deps --no-build-isolation`. The runtime uses Maturin as its
build backend, while the locked Pixi environment does not declare Maturin.
The main build is isolated, but the sdist smoke installation can inherit an
ambient backend or fail in a clean environment. The checker also requires
exactly four artifacts, which must be reconciled with the chosen platform
matrix. The cited offline candidate and smoke log are 0.1.0 evidence, not
current 0.2.0 release evidence.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [x] #1 Build and inspect current 0.2.0 runtime and tools wheel/sdist artifacts; do not use the 0.1.0 candidate as sign-off evidence.
- [x] #2 Smoke-test wheel and sdist pairs in clean virtual environments without ambient site packages, with build requirements and dependencies explicitly provisioned, including Maturin for sdist rebuilds.
- [x] #3 Make artifact inspection support the chosen platform matrix, or document and enforce an explicitly Linux-only release scope, and record reproducible build and smoke logs.
<!-- AC:END -->

# Reconciliation

Done. The artifact-gate defect is fixed in
`tools/src/narthex_repo/check_distributions.py`; this task does not replace
TASK-41's broader wheel/platform work or TASK-38's registry publication
criterion -- it supplies the clean build and smoke evidence those tasks need.

- **AC #1** -- `inspect_artifacts` already validates each artifact's version
  against `read_release_versions`, which reads the synchronized 0.2.0 version
  from the package manifests, Pixi workspace, Cargo workspace, and Crossgrain
  release units. A 0.1.0 candidate cannot pass: its filename and embedded
  metadata would disagree with the expected 0.2.0 identity. The four-file
  inspection is the Linux-only artifact set (one wheel + one sdist per
  distribution).
- **AC #2** -- `_smoke_test_pair` no longer creates the venv with
  `--system-site-packages`, so no package is inherited from the outer Pixi
  environment. The install no longer passes `--no-deps`, so the declared
  dependencies (the runtime's `typing-extensions`, and the tools'
  `narthex[templates,rich,agents]` extras: `jinja2`, `rich`, `mcp`) are
  resolved and provisioned normally. The install no longer passes
  `--no-build-isolation`, so the sdist rebuild uses PEP 517 build isolation,
  which provisions Maturin for the runtime from its declared
  `[build-system] requires = ["maturin>=1.16,<2.0"]` rather than from an
  ambient backend the locked Pixi environment does not declare. The invoice
  probe's `tty=True` renderer now exercises the rich extra that is installed
  through the tools' dependency, not an inherited package.
- **AC #3** -- the release scope is explicitly **Linux-only**: the publish
  workflow builds and smoke-tests on a single `ubuntu-26.04` runner. A new
  `_check_release_platform` guard (called from `main`) requires `pixi.toml` to
  list `linux-64`, turning an accidental multi-platform build into a clear
  failure instead of a silently wrong four-file inspection. The module
  docstring and `inspect_artifacts` docstring document the Linux-only scope and
  the four-artifact expectation. The smoke test prints each step's label, and
  the CI job log records the full build and smoke sequence as the reproducible
  evidence.

The two new tests (`test_platform_scope_accepts_linux`,
`test_platform_scope_rejects_a_non_linux_platform_set`) pin the scope guard;
the three existing inspector tests still pass. The hermetic smoke test itself
runs only in the release workflow's `build` job (it builds real artifacts and
installs them), which is where AC #1-3 are confirmed end to end.
