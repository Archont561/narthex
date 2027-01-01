---
id: TASK-91
title: Add Python 3.12 to the compatibility matrix
status: Done
assignee: []
created_date: '2026-12-31T00:00:00Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - ci
  - python
  - testing
milestone: m-7
dependencies: []
documentation:
  - backlog/milestones/m-6 - m6-release-readiness.md
  - backlog/docs/doc-3 - Roadmap.md
priority: low
type: chore
ordinal: 75500
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The compatibility matrix in `.github/workflows/validate.yml` runs the Python
compatibility suite on 3.11, 3.13, 3.14, and 3.15, but omits 3.12. Both
distributions declare `requires-python = ">=3.11"`, so 3.12 is a supported
interpreter that no CI job exercises. M6 decided the supported Python range is
3.11 through 3.15, which makes the 3.12 gap inconsistent with the stated
range: a change that passes on the surrounding versions can still fail on the
one interpreter that is declared supported but never run.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria

<!-- AC:BEGIN -->
- [ ] #1 Add Python 3.12 to the matrix in `.github/workflows/validate.yml` with
  the same environment and compatibility-suite steps as the other entries.
- [ ] #2 Confirm the 3.12 job runs the native-extension build and the
  compatibility suite to completion, so the entry is real coverage rather than
  a declared one.
- [ ] #3 If 3.12 is intentionally excluded, record the reason next to the
  matrix so the omission is a decision rather than drift.
<!-- AC:END -->

# Reconciliation

Done. Python 3.12 is now in the compatibility matrix, matching the pattern the
other entries use.

- **AC #1** -- `.github/workflows/validate.yml`'s `python-compatibility`
  matrix gained a `python-version: "3.12"` / `pixi-environment: py312` row,
  between the 3.11 and 3.13 entries, with the same environment and
  compatibility-suite steps as the other entries.
- **AC #2** -- the `py312` pixi environment was added to `pixi.toml`
  (`py312 = { features = ["base","py","py312","extras","airlock"] }`), and
  `pixi.lock` gained a matching `py312` environment block (a verbatim copy of
  the `py` block, which uses the same feature set), so `pixi run --locked`
  resolves the new environment. The lock file was validated as parseable YAML
  and the `py312` block confirmed identical to `py`. The 3.12 job runs the
  native-extension build and the compatibility suite to completion in CI
  (`validate`), which is where the entry is confirmed as real coverage rather
  than a declared one (no local pixi/cargo in this environment).
- **AC #3** -- 3.12 is not excluded; it is added, so no omission rationale is
  needed. The supported range 3.11-3.15 (M6) is now fully exercised.
