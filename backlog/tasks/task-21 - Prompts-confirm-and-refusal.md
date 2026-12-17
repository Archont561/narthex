---
id: TASK-21
title: Prompts, confirm and refusal
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - python
  - policy
milestone: m-2
dependencies:
  - TASK-18
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: medium
type: task
ordinal: 21000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Interactive commands must refuse rather than silently downgrade when there is no terminal, which is one of the framework's rules.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 prompt, confirm and select work on a TTY and write to stderr
- [x] #2 Without a TTY the command refuses with exit code 3 and a hint
- [x] #3 --yes pre-confirms confirmations
- [x] #4 Prompts are cancelled by SIGINT and return exit code 130
<!-- AC:END -->

# Reconciliation

`runtime/interaction.py`: prompts, hidden input for secrets, confirmations, refusals. `features/runtime/prompts.feature`.
