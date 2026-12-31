---
id: TASK-16
title: Manifest and CLI entry
status: Done
assignee: []
created_date: '2026-12-03T22:58:48Z'
updated_date: '2026-12-03T22:58:48Z'
labels:
  - python
  - core
milestone: m-1
dependencies:
  - TASK-2
documentation:
  - backlog/docs/doc-14 - Python-authoring-with-an-HTTP-surface.md
priority: high
type: task
ordinal: 16000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The manifest is the serialised IR. It is needed for parity checks now and for the fast path later, and the CLI entry turns the app into a program.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 myapp manifest prints the IR as JSON with stable key order
- [x] #2 The CLI entry runs the app with argv, environment and terminal detection
- [x] #3 --help and --version work without constructing providers
- [x] #4 The manifest matches the schema and is identical for the same app across runs
<!-- AC:END -->

# Reconciliation

`[project.scripts] narthex = 'narthex.cli:main'` exists, and it was the whole of the CLI
entry before this task.

*Done 2026-12-03.*

- **AC1.** `narthex manifest --target m:app` prints `App.document()` as JSON. The key
  order is the one `serialize` builds every descriptor in, not `sort_keys`: a diff then
  reads as the tree does. The file is `narthex.json` beside the code.
- **AC2.** The entry point was already there and is the framework's own engine: argv,
  `os.environ`, `isatty`. Nothing added.
- **AC3.** `--version` is new, and answered in `drive` before `invoke`, from
  `App(version=...)` alone: `tests/cli/test_app.py` replaces `get_toolchain` with a
  factory that raises, and `--version` still prints. It is a root word (§7 of doc-18),
  so it works wherever it stands before `--`, and an unknown option suggests it.
- **AC4.** Two runs of the same app are byte-identical (`test_the_same_app_writes_the_same_manifest_twice`).
  The *schema* is the reader's: `serialize.validate_document` is strict about unknown
  keys and the IR version, while the lightweight walkers check only the version, and
  `tests/test_ir*.py` already pin every key doc-19 lists. No schema file is produced,
  and none is claimed.
- **`--check`** (doc-15 §2, rule C001) compares the file with the code and refuses with
  exit 5 and the first line that differs. A project with no manifest is not in drift:
  a manifest is written when asked for or by a build, not on every run.
- **Not done here, and where they belong:** manifest drift inside `narthex check`
  (C001's home is the lint rule list, task 15/2); the launcher embedding these bytes
  (task 42).
