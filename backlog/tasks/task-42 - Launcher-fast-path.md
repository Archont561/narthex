---
id: TASK-42
title: Launcher fast path
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - rust
  - packaging
milestone: m-4
dependencies:
  - TASK-41
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: low
type: task
ordinal: 42000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The manifest makes help, version, completions and usage errors answerable without starting Python, which is the startup budget. In 0.2 the launcher is a native binary target that ships beside the extension module; anything with a handler still starts the Python runtime.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A native launcher embeds the manifest
- [ ] #2 --help and --version answer from the manifest within the startup budget
- [ ] #3 Usage errors are produced from the manifest
- [ ] #4 Anything that needs a handler starts the Python runtime
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The manifest and native runtime exist, but the native launcher and its startup-budget criteria remain open.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
