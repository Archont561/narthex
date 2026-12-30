---
id: NRX-3
title: Add project and settings diagnostics to check and doctor
status: To Do
assignee: []
created_date: '2026-12-30T15:00:33Z'
labels:
  - python
  - cli
dependencies:
  - NRX-1
  - NRX-2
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
- [ ] #1 narthex check validates settings declarations and selected project-layout rules with actionable findings.
- [ ] #2 narthex doctor --target reports the app target, settings model, and local config-file presence; an absent optional config file is not a failure.
- [ ] #3 Tests cover missing settings, invalid settings, missing generated files, and apps without a cli/ directory.
<!-- AC:END -->
