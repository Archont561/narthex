---
id: NRX-2
title: Define source-layout projection and generated entry points
status: To Do
assignee: []
created_date: '2026-12-30T15:00:31Z'
updated_date: '2026-12-30T15:31:58Z'
labels:
  - python
  - cli
dependencies:
  - NRX-1
documentation:
  - backlog/docs/doc-33 - CLI-project-and-source-layout-model.md
priority: medium
type: task
ordinal: 2000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Define how the static project model projects required, optional, generated, and user-owned files, including an optional `assets/` tree and its canonical keys. Cover flattened apps without `cli/`, modular command registries, services, contracts, adapters, domain code, settings, templates, and thin generated `__main__.py` and `__init__.py` shims. Preserve user edits and avoid a closed filesystem whitelist. The tools project model owns asset discovery; runtime only exposes a neutral registry if approved.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The convention supports flattened and cli-separated apps without requiring every optional directory.
- [ ] #2 Scaffolding generates deterministic entry shims and marks generated files without overwriting user changes without explicit force.
- [ ] #3 Layout validation distinguishes required, optional, generated, and user-owned files and has tests for missing, stale, and unexpected cases.
- [ ] #4 The projection covers an optional `assets/` tree with canonical keys and distinguishes project assets from generated and user-owned files.
- [ ] #5 No tool-specific generator, template, command-group, or project directory is required in a generated application.
<!-- AC:END -->
