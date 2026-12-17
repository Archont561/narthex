---
id: TASK-26
title: 'Example: wrapper around another CLI'
status: Done
assignee: []
created_date: '2026-12-03T22:58:49Z'
updated_date: '2026-12-03T00:00:00Z'
labels:
  - example
milestone: m-2
dependencies:
  - TASK-24
documentation:
  - backlog/docs/doc-16 - Development-plan-prototype-first-then-port.md
priority: medium
type: task
ordinal: 26000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Wrapping an existing command-line tool is a common use case and tests streaming output, exit-code mapping and argument passthrough.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The example wraps a real external CLI and streams its output
- [x] #2 Exit codes from the wrapped process map to failure kinds
- [x] #3 Arguments are validated before the external process starts
- [x] #4 It passes a small scenario set
<!-- AC:END -->

# Reconciliation

Nothing existed: there is no `examples/` directory.

**What this turned out to be.** Passthrough did not exist at all --
`args: list[str]` as a positional was silently *one* word (`forward a b` exited 2),
so the task was a framework feature before it was an example. Two changes to the
framework, one example, and three decisions taken with the author:

1. **`list[str]` as a positional is variadic** (`nargs="*"`): the rest of the line,
   zero or more words, in order, never `[required]`, and never a shared default
   (a factory, so no call sees another's words). A `list[str]` *option* still takes
   one word per occurrence -- same spelling, different input.
2. **The rule is positional.** Before the variadic's first word an option is the
   command's own and an undeclared one is refused; from the first word on, every
   token is a word of it, an option word included. This was the author's decision:
   a wrapper cannot declare its tool's flags, and refusing `ps -a` makes a wrapper
   useless. The exception is a root flag (`--json`, `-h`, ...), which has no other
   spelling and is taken wherever it stands -- a variadic can never make an option
   "closed", so there is no later position it could have been meant at.
3. **`--` keeps working**, and is the way to hand a dash-word over before the line
   has begun (`run -- -x`); after a word, it adds words rather than closing
   anything. It is never a word itself.
4. **A variadic must be the last positional**; declaring one before another is a
   startup error naming what would follow it.

**Streaming, actually streaming** (also the author's decision): the tool *inherits*
the invocation's streams through `get_host`, so a progress bar draws on a terminal
and a pipe stays a pipe -- verified by a shell test: a tool that writes, sleeps and
writes again has its first line read at 0.09 s and its second at 0.69 s. A stream
that is not the process's own (a test's buffer) cannot be given to a child process,
so that path is fed and read back; both are covered. The wrapper's own line goes to
**stderr**, so `dockerish run ps | wc -l` counts the tool's lines only. `Host` gained
a `stdin` property (an empty stream on the MCP host), which is what lets a wrapped
tool ask a question and be answered.

**Exit codes.** `SystemExit(n)` needed no code change: 7 -> 7, 42 -> 42, nothing on
either stream. A tool that is *not there* never starts, so it is `NotFound` (4) with
a hint, which is AC #3's distinction in one place.

**AC #3 -- validation before launch.** Conversion happens at declaration time, so a
typed word that does not convert fails before the handler body, and therefore before
the tool starts. The author took that as the criterion, satisfied as it stands.

One bug found on the way: an empty variadic defaulted to a shared `[]`; it is a
factory now, tested by mutating the list across calls.

The example is `examples/wrapper/` (`dockerish`, wrapping `$DOCKERISH_TOOL`, which
defaults to `docker`), with 35 tests. At the time this task was completed, it was
included in the sdist through `MANIFEST.in`.

**Current layout.** The examples now live at the repository root and are tested as
the separate `examples` Crossgrain project. The Narthex sdist intentionally excludes
them.
