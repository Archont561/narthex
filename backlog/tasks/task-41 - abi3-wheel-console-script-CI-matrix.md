---
id: TASK-41
title: abi3 wheel, console script, CI matrix
status: In Progress
assignee: []
created_date: '2026-12-03T22:58:51Z'
updated_date: '2026-12-31T00:00:00Z'
labels:
  - packaging
milestone: m-4
dependencies:
  - TASK-40
documentation:
  - backlog/docs/doc-13 - One-Rust-runtime-three-authoring-experiences.md
priority: low
type: chore
ordinal: 41000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The Rust-backed package has to install everywhere the pure-Python one did, with a fallback when the extension is missing.
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 maturin builds an abi3 wheel and a console script
- [ ] #2 CI builds wheels for Linux, macOS and Windows on x86_64 and arm64
- [ ] #3 ~~The pure-Python engine is used when the extension is not available~~ -- superseded by TASK-80 and decision-28: native-only, no fallback exists (TASK-71 deleted the engine)
- [ ] #4 The installed package passes the suite on every platform in the matrix
<!-- AC:END -->

# Reconciliation

Reopened 2026-12-18 under decision-28: narthex 0.2 is Rust-based through PyO3.
Maturin and the native wheel build exist; the cross-platform wheel matrix and installed-package matrix remain open.

M-6 decision (2026-12-17): Linux, macOS, and Windows wheels on x86_64 and
arm64 remain required. A missing native extension does not enable the former
pure-Python fallback; that wording is superseded by TASK-80 and the native-only
decision. This task remains open.

# History

Dropped under decision-27 on 2026-12-10; reopened under decision-28 on
2026-12-18. The drop note is historical, not the current status.

# Implementation notes

## The toolchain question: Isolock, not a download

The wheel is built by maturin, and until this task nothing confined maturin: the
build ran `python -m build` with build isolation on, so the backend that produces
the wheel was resolved from PyPI at build time -- an input no lock in the
repository names, which is the one hole TASK-71's airlock leaves open.

The fix, in the order it lands:

1. **maturin is a member of the closure.** `pixi.toml`'s `py` feature names
   `maturin = ">=1.16,<2"`, so `pixi.lock` pins it and Isolock verifies it like
   `rust`, `cargo` and every crate. It arrives with the profile the rest of the
   toolchain arrives with, and `isolock-offline` already proves that profile
   builds the workspace without Pixi on `PATH`.
2. **The build stops isolating.** `build_distribution.py` passes
   `--no-isolation` and refuses to build when the backend is absent, naming the
   profile that carries it. A missing backend is a missing profile, not a reason
   to reach a channel.
3. **The closure is republished.** `pixi-lock` write-back -> `isolock-plan`
   (`.isolock/plans/dev-linux-64.lock` + `isolock.ingest.json`) -> `isolock.yml`
   payloads (`registry=conda`) -> `isolock.yml` `operation=profile`. After that
   `isolock fetch --profile dev` carries maturin and the wheel is built from
   verified storage alone.

## Still open, and what it needs

- **AC#1** is proven by a release rehearsal (`workflow_dispatch` of `release.yml`,
  which builds the four distributions and smoke-tests them without publishing).
- **AC#2 (linux-aarch64)** -- add `linux-aarch64` to the profile's `platforms`
  plus a `.platform-tools.linux-aarch64.seeds` entry, and run on
  `ubuntu-24.04-arm`; no cross-compiler is planned (`cross`/`zig` are not in the
  closure, and a native arm runner makes them unnecessary).
- **AC#2 (macOS/Windows)** is a decision before it is a configuration: decision-25
  says "nothing restores a toolchain on macOS or Windows; developers there run
  `pixi install --locked`, and hermetic CI stays on linux-64". Either that
  decision gains a per-platform profile (seeds for the macOS/Windows `isolock` and
  `pixi` binaries, wheel-repair tools such as `delocate`/`delvewheel`, and the
  `platform` choices in `isolock.yml` and `isolock-plan.yml`), or those legs stay
  `pixi install --locked` -- locked, but outside the airlock.
- **AC#4** -- the interpreters already exist as Pixi environments (`py311` ..
  `py315`), and a profile names exactly one (`environment = "py"`). Because the
  wheel is abi3 (`pyo3` feature `abi3-py311`), one wheel per platform/arch covers
  every interpreter; the matrix is platforms.
