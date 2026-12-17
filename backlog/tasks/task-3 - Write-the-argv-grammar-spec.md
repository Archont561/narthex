---
id: TASK-3
title: Write the argv grammar spec
status: Done
assignee: []
created_date: '2026-12-03T22:58:47Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - spec
  - parser
milestone: m-0
dependencies: []
documentation:
  - backlog/docs/doc-17 - Ontology-map.md
priority: high
type: task
ordinal: 3000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Two parsers have to accept and reject exactly the same command lines. The grammar is the most visible part of a CLI, so it is fixed in writing before either parser exists.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Long, short, bundled, =, --, negation, repetition and arity rules are specified with examples
- [x] #2 Precedence argv > env > default is stated, including how an empty environment value is treated
- [x] #3 The rule for negative numbers as positional values is specified
- [x] #4 Unknown options produce a usage error with a suggestion, and the matching rule is defined
<!-- AC:END -->

# Reconciliation

**Done, after the fact.** `backlog/docs/doc-18 - The-argv-grammar.md` is the spec, written
from `runtime/argv/` and checked against it: every example in it was run before it was
written down.

Settled on contact:

- **AC3 is not what the implementation does.** The criterion asks for a rule for
  negative numbers *as positional values*; the implementation treats a token matching
  `-.?\d` as a value everywhere, so `--times -4` works without `--`, not only a bare
  `-5`. The spec states the implemented rule and says why: a caller should not have to
  know which input a number is destined for in order to spell it.
- **Two things the criterion did not anticipate**, both found by probing rather than by
  reading: a command may not declare a flag whose spelling is a root flag's
  (`yes: bool = Option(False)` is refused at startup), and bundling is *not* in the
  grammar (`-abc` is not `-a -b -c`). Both are in the spec, the first as a refusal and
  the second as a decision.
- **AC1's "long, short, bundled" is answered by saying short is not short**: the
  framework declares `-h` and `-y` and nothing else, so there is no short-flag table to
  document and no POSIX meaning to inherit.
- **AC2 (precedence) belongs to task 44's territory as much as here.** It is stated in
  both, because the two readers differ: this one needs the *parsing* answer ("a value
  from argv is never overridden"), and 44 needs the provenance answer ("and here is
  where it came from"). Neither duplicates the other's detail.
- **AC4's matching rule is one function**, `difflib.get_close_matches(..., cutoff=0.75)`,
  used for commands and root flags alike. The spec states the cutoff because a second
  implementation that picks a different one will suggest different words.
