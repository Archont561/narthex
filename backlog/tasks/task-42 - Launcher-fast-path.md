---
id: TASK-42
title: Launcher fast path
status: Dropped
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-03T00:00:00Z'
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
The manifest makes help, version, completions and usage errors answerable without starting Python, which is the startup budget.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A native launcher embeds the manifest
- [ ] #2 --help and --version answer from the manifest within the startup budget
- [ ] #3 Usage errors are produced from the manifest
- [ ] #4 Anything that needs a handler starts the Python runtime
<!-- AC:END -->

# Reconciliation

No Rust code exists.

# Dropped

Dropped: narthex is Python only; see decision-27.
