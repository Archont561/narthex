---
id: TASK-42
title: Launcher fast path
status: To Do
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - rust
  - python
  - packaging
milestone: m-4
dependencies:
  - TASK-41
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: medium
type: task
ordinal: 42000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The manifest makes help, version, completions and usage errors answerable
without importing the application, which is where the startup budget goes. Two
things are measurable and one is structurally out of reach.

**What the budget is made of.** Measured on 2026-12-31, median of twenty runs,
in CPython 3.11 on Linux: a bare interpreter costs about 10 ms, `import
tomllib` about 18 ms, and `import importlib.metadata` about 45 ms. `narthex/__init__.py`
pays the last two at import time: it imports `importlib.metadata` and
`tomllib`, and `_load_version()` runs on import, parsing `pyproject.toml` in a
checkout or scanning installed distributions in a wheel. That is tens of
milliseconds before a single framework module is imported, and it is the
framework's own cost, not the author's.

**What the wheel can answer.** `narthex_native.run(document, argv, host=...)`
already takes the IR as a string, so a manifest that ships with the wheel is
enough to answer `--help`, `--version`, completions and usage errors without
importing the application. The floor is then the interpreter plus the
extension: roughly 20 ms, not the 2 ms a purpose-built binary would reach.

**What is not available.** A per-app native launcher is rejected by
decision-29: it would require a Python author to build Rust, which contradicts
the delivery model where the engine ships inside the wheel. So this task is the
manifest path the installed wheel pays for itself, with the interpreter floor
stated rather than hidden.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 The installed wheel answers --help, --version, the completion scripts and usage errors from a manifest it ships, without importing the application module
- [ ] #2 Importing the framework no longer pays a distribution scan or a pyproject.toml parse: the version comes from the extension or from a lazily computed attribute, and the import stops pulling importlib.metadata and tomllib
- [ ] #3 The manifest is shipped as package data and kept fresh by narthex manifest --check (rule C001), with the failure a stale manifest produces recorded and tested
- [ ] #4 Each of those answers lands inside the startup budget recorded by a measurement leg in CI over examples/invoice-py (--help, --version and a completion script), with the interpreter floor stated: roughly 10 ms bare, roughly 20 ms with the extension loaded
- [ ] #5 A command with a handler imports the application then and behaves exactly as app.run() does, byte for byte on the channels the conformance script compares
- [ ] #6 No per-app native binary, and no cargo invocation from a Python author: the only Rust artifact a Python tool ships is the extension inside the wheel
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
The manifest and native runtime exist, but the native launcher and its startup-budget criteria remain open.

# Reconciliation

Rewritten 2026-12-31 under decision-29. The native-binary launcher is rejected:
it would make every Python author build Rust, and the 0.2 delivery model is one
engine inside a wheel. The task keeps its intent -- answer what the manifest can
answer, before the application is imported -- and loses the artifact. The
startup budget it names is therefore the interpreter floor, measured by a CI leg
rather than asserted, and the framework's own import-time metadata cost is part
of the budget rather than somebody else's problem.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.
