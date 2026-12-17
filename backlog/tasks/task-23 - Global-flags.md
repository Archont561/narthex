---
id: TASK-23
title: Global flags
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - parser
milestone: m-2
dependencies:
  - TASK-11
documentation:
  - backlog/docs/doc-15 - The-toolchain-CLI-lint-check-dev-build-dropped.md
  - backlog/docs/doc-17 - Ontology-map.md
priority: medium
type: task
ordinal: 23000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The built-in flags are part of the CLI contract and must behave the same for every command.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 --format, --json, --verbose, --quiet, --yes, --help and --version behave as specified
- [x] #2 Global flags are accepted before or after the command path
- [x] #3 A command that declares a colliding flag fails at registration
- [x] #4 --verbose and --quiet control diagnostics on stderr without touching data on stdout
<!-- AC:END -->

# Reconciliation

All seven root flags: `--help`, `--json`, `--dry-run`, `--no-input`, `--yes`, `--set`, `--debug`, `--no-color`, with `-h` and `-y` aliases.
