---
id: NRX-1
title: Define the static NarthexProject model and ownership
status: To Do
assignee: []
created_date: '2026-12-30T15:00:28Z'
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
The architecture discussion distinguished the runtime narthex.App command tree from a static description of src/<app_name>/. Define the project model and its ownership without making the runtime depend on tool-specific layout. Resolve the proposed name and location, including whether it belongs at project.py or domain/project.py.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The model has an explicit owner in narthex-tools and leaves the runtime narthex.App API unchanged.
- [ ] #2 The model represents package and root, entry point, settings, layout expectations, and generated files.
- [ ] #3 Validation covers invalid project descriptions and preserves the runtime-to-tools dependency boundary.
<!-- AC:END -->
