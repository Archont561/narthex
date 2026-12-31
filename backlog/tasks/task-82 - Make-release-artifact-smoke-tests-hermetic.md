---
id: TASK-82
title: Make release artifact smoke tests hermetic
status: To Do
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
- [ ] #1 Build and inspect current 0.2.0 runtime and tools wheel/sdist artifacts; do not use the 0.1.0 candidate as sign-off evidence.
- [ ] #2 Smoke-test wheel and sdist pairs in clean virtual environments without ambient site packages, with build requirements and dependencies explicitly provisioned, including Maturin for sdist rebuilds.
- [ ] #3 Make artifact inspection support the chosen platform matrix, or document and enforce an explicitly Linux-only release scope, and record reproducible build and smoke logs.
<!-- AC:END -->

# Reconciliation

This task covers the artifact-gate defect found by the audit. It does not
replace TASK-41's broader wheel/platform work or TASK-38's registry
publication criterion; TASK-82 supplies the clean build and smoke evidence
those tasks need. The smoke-test environments must not inherit packages from
the outer Python environment.
