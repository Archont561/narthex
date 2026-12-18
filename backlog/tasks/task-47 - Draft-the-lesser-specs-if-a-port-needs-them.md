---
id: TASK-47
title: Draft the lesser specs, if a port needs them
status: Dropped
assignee: []
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - spec
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-18 - The-argv-grammar.md
  - backlog/docs/doc-19 - The-IR-version-1.md
priority: low
type: task
ordinal: 47000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The one place left where the framework's behaviour exists as code but not as prose: help
layout, the error taxonomy, the renderers, dependency injection, and the scenario and
stage-fixture formats. Tasks 4-8 were five separate pre-implementation specs; they are
now one task, and it is deliberately **not** started.

It becomes worth doing when the Rust port (M3) is real and a port author needs a prose
contract for one of the five. Then write *that* one, from the code, and only that one --
the way tasks 2 and 3 were written.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 A port author has said which of the five they need, or the task stays unstarted
- [ ] #2 Whatever is written is checked against the code it describes, example by example
- [ ] #3 Nothing is written that duplicates a file already enforced by a type checker or a golden test
<!-- AC:END -->

# Reconciliation

Not a rewrite of tasks 4-8 so much as their residue. Two things were true of all five:

- **Each subject already has a machine-checkable authority.** The help layout is pinned
  by golden files, the error taxonomy by exit-code scenarios, the renderers by the
  `Output` protocol that `PlainOutput` and `RichOutput` both satisfy and a type checker
  enforces, DI by the resolver's tests, and the scenario format by the Gherkin files
  themselves. A prose spec would be a *third* copy, kept in step by hand.
- **None of them is a contract between two implementations the way the argv grammar and
  the IR are.** A port can be checked against `features/` and against the IR; it cannot
  be checked against a paragraph about how help is laid out.

So the group split in two: the two that *are* contracts were written (tasks 2, 3), and
this one holds the five that are not, unstarted, with the reason recorded. If the port
happens, this task is where the need shows up rather than where it is guessed at.

# Dropped

Dropped: its trigger is a port author asking for one of the five, and decision-27
removed the port. The subjects keep their machine-checkable authorities above; if a
prose contract is ever needed it is written from the code then, under a new task.
