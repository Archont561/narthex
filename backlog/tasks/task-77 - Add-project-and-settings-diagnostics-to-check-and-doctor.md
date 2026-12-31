---
id: TASK-77
title: Add project and settings diagnostics to check and doctor
status: Done
assignee: []
created_date: '2026-12-30T15:00:33Z'
labels:
  - python
  - cli
dependencies:
  - TASK-75
  - TASK-76
documentation:
  - backlog/docs/doc-33 - CLI-project-and-source-layout-model.md
priority: medium
type: task
ordinal: 3000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Extend the tooling so project layout and app settings can be inspected without confusing environment health with project validity. doctor should report diagnostics, while check enforces declarations and selected layout rules. Distinguish a missing settings model from a missing optional config file and preserve support for apps without a cli/ directory.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 narthex check validates settings declarations and selected project-layout rules with actionable findings.
- [x] #2 narthex doctor --target reports the app target, settings model, and local config-file presence; an absent optional config file is not a failure.
- [x] #3 Tests cover missing settings, invalid settings, missing generated files, and apps without a cli/ directory.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented tools-owned project diagnostics for `check` and target-aware `doctor`. Check now reports static declaration errors, settings mismatches or invalid models, and required/stale layout findings while leaving optional config files and flattened apps valid. Doctor retains environment-only output without a target and adds target, settings, and config rows with one. Added CLI regression coverage and updated affected goldens. Verified with 245 passed, 12 skipped (including `--goldens`), mypy across 51 tools source files, Ruff, rude, pyflakes, and import-linter.
<!-- SECTION:FINAL_SUMMARY:END -->
