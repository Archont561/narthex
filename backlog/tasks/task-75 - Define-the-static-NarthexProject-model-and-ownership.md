---
id: TASK-75
title: Define the static NarthexProject model and ownership
status: Done
assignee: []
created_date: '2026-12-30T15:00:28Z'
updated_date: '2026-12-30T15:59:30Z'
labels:
  - python
  - cli
dependencies: []
documentation:
  - backlog/docs/doc-33 - CLI-project-and-source-layout-model.md
priority: medium
type: task
ordinal: 1000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Define the static `NarthexProject` model and ownership in `narthex-tools`. Separate the `narthex` library responsibilities (declarations, IR, execution, generic context and ports) from the `narthex` CLI responsibilities (project discovery, layout, settings inspection, assets, scaffolding and project template services). Keep the tools-internal module organization separate from the generated application layout; do not require a `project/` directory in applications. Define how a project asset registry is injected through a neutral port without runtime importing tools.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The model has an explicit owner in narthex-tools and leaves the runtime narthex.App API unchanged.
- [x] #2 The model represents package and root, entry point, settings, layout expectations, and generated files.
- [x] #3 Validation covers invalid project descriptions and preserves the runtime-to-tools dependency boundary.
- [x] #4 The split assigns runtime declarations, IR and execution to `narthex`, and project loading, assets and project template services to `narthex-tools`.
- [x] #5 The tools-internal model location is not prescribed as a generated application directory or public layout.
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Implemented the tools-owned immutable project model, pyproject loader, aggregated validation, keyed asset provider, and CLI loader integration. Runtime narthex.App is unchanged and no generated-application directory is required. Verified with 215 passed, 5 skipped; mypy, Ruff, rude, pyflakes, import-linter, and wheel packaging checks passed.
<!-- SECTION:FINAL_SUMMARY:END -->
