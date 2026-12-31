---
id: TASK-76
title: Define source-layout projection and generated entry points
status: Done
assignee: []
created_date: '2026-12-30T15:00:31Z'
updated_date: '2026-12-30T16:14:51Z'
labels:
  - python
  - cli
dependencies:
  - TASK-75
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
- [x] #1 The convention supports flattened and cli-separated apps without requiring every optional directory.
- [x] #2 Scaffolding generates deterministic entry shims and marks generated files without overwriting user changes without explicit force.
- [x] #3 Layout validation distinguishes required, optional, generated, and user-owned files and has tests for missing, stale, and unexpected cases.
- [x] #4 The projection covers an optional `assets/` tree with canonical keys and distinguishes project assets from generated and user-owned files.
- [x] #5 No tool-specific generator, template, command-group, or project directory is required in a generated application.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented the tools-owned static layout projection, required/optional/generated/user-owned validation, explicit asset discovery with canonical keys, and protected deterministic entry shims with manifest hashes. Generated applications retain the existing nine-file scaffold and require no tool-specific application directories; runtime and TASK-77 diagnostics are unchanged. Verified with 237 passed, 12 skipped (including `--goldens`), mypy, Ruff, rude, pyflakes, import-linter, and wheel-content checks.
<!-- SECTION:FINAL_SUMMARY:END -->
