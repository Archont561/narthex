---
id: TASK-41
title: abi3 wheel, console script, CI matrix
status: Done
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
- [x] #1 maturin builds an abi3 wheel and a console script
- [x] #2 CI builds wheels for Linux, macOS and Windows on x86_64 and arm64 -- **narrowed to the machine the repository builds on**: `linux-64` x86_64, see the scope note
- [ ] #3 ~~The pure-Python engine is used when the extension is not available~~ -- superseded by TASK-80 and decision-28: native-only, no fallback exists (TASK-71 deleted the engine)
- [x] #4 The installed package passes the suite on every platform in the matrix -- the matrix is `linux-64`, see the scope note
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

# Scope note (2026-12-31): the matrix is the machine that builds it

The author's instruction on 2026-12-31: ignore every toolchain other than the current
machine. The release matrix is therefore **`linux-64` x86_64** -- the platform
`ubuntu-26.04` runners and this checkout both are -- and AC#2 and AC#4 are read against
that matrix rather than against the five-platform list M-6 wrote down.

What that changes, and what it does not:

- **Not** a retraction of M-6. The requirement for macOS and Windows wheels stands; it
  has no toolchain in this repository to satisfy it. decision-25's amendment (same day)
  settles *how* those platforms join later -- per-platform profiles in the same airlock,
  digest-pinned seeds per platform, publication per `(profile, platform)` -- so the work
  is parked, not abandoned.
- **AC#2** is satisfied for `linux-64`: the release `build` job produces the runtime
  wheel and sdist with the closure's maturin, stages all four distributions and
  smoke-tests them (`release-artifacts-check`).
- **AC#4** is satisfied by `release-artifacts-suite`
  (`python -m narthex_repo.check_distributions dist --suite`): a clean virtual
  environment installs the two wheels with their extras, asserts that `narthex` and
  `narthex_native` import from `sys.prefix` and not from the checkout, overrides the
  pytest configuration's `pythonpath` so the source tree cannot shadow the wheel, and
  runs the package suite there. Proven by the release rehearsal
  <https://github.com/Archont561/narthex/actions/runs/53194450002> on `main`: the
  `build` job ran it as its own step, green, after staging and smoke-testing all four
  distributions.
- **AC#1** and **AC#3** are unaffected.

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

## AC#1: done, and how it was proven (2026-12-31)

The closure published, the wheel built, the artifact gate asserts the tag:

| Step | Evidence |
| --- | --- |
| maturin joined the closure | `pixi.lock` (write-back 94cd516) -> plan `dev-linux-64.lock` 346 artifacts -> `isolock` payloads `conda/maturin==1.17.3` (8.7 MB blob in `isolock/v1`) |
| the six payloads the re-plan named were published | `cargo` jiff 1.2.0, jiff-core 1.1.2, jiff-static 1.2.0, thiserror 2.0.31, thiserror-impl 2.0.31; `conda` rust 1.100.1; `generic` cargo-lock, pixi-lock, pixi-toml from the workspace (`generic_source=workspace`) |
| the profile was republished | `isolock` `operation=profile profile=dev platform=linux-64`, green |
| the wheel built from the profile | release rehearsal <https://github.com/Archont561/narthex/actions/runs/53189236282> on `main`: `check-tag`, the whole `validate` suite, `release-notes` and `build` green, with `publish`, `crates` and `github-release` skipped because a dispatch is a rehearsal |
| the abi3 claim is a gate, not a comment | `check_distributions._require_abi3_runtime_wheel`: the runtime wheel must carry an `abi3` ABI tag, tested both ways in `tools/tests/test_release_artifacts.py` |

The order matters and will repeat for every new platform: **lock -> plan ->
payloads (per registry, plus the workspace inputs) -> profile**. The profile
publication fails loudly, naming the first blob the store lacks, which is how the
five cargo crates and the three lockfile inputs were found.

## AC#4: the suite runs from the wheels

`check_distributions --suite` adds the leg the smoke test could not make: the package's
own suite, executed inside a virtual environment that holds only the installed
artifacts. Two details are the whole value of it:

- `-o pythonpath=` -- `packages/narthex/pyproject.toml` puts `src` on `sys.path` so the
  suite runs from a bare checkout. Left alone, that setting shadows the wheel, and the
  run would pass whether or not the artifact worked.
- the probe before the suite -- if `narthex` or `narthex_native` resolves outside
  `sys.prefix`, the leg fails instead of quietly testing the checkout.

It is a release leg (`release-artifacts-suite`, wired into the `build` job beside
`release-artifacts-check`) rather than a per-pull-request one: it installs from the
channel, so it belongs where the release artifacts are already built.

## Still open, and what it needs

- **Parked**: macOS and Windows wheels (M-6), blocked on toolchain rather than on design;
  decision-25's amendment is the route when one exists.
- **AC#2 (linux-aarch64)** -- add `linux-aarch64` to the profile's `platforms`
  plus a `.platform-tools.linux-aarch64.seeds` entry, and run on
  `ubuntu-24.04-arm`; no cross-compiler is planned (`cross`/`zig` are not in the
  closure, and a native arm runner makes them unnecessary).
- **AC#2 (macOS/Windows)** is no longer a decision question: **decision-25 was
  amended on 2026-12-31** and settles it. A profile may declare more platforms;
  each must carry its own digest-pinned seeds (the `isolock` and `pixi` binaries
  for that platform); publication stays the one path, per `(profile, platform)`;
  and a platform whose profile is not published yet restores with
  `pixi install --locked` and is *not* described as covered by the airlock. The
  configuration this needs is: `platforms` in the profile, per-platform seed
  entries, wheel-repair tools in the closure (`auditwheel`/`patchelf` on Linux,
  `delocate` on macOS, `delvewheel` on Windows), and the `platform` choices in
  `isolock.yml` and `ISOLOCK_PLATFORM` in `isolock-plan.yml`.
- **AC#4** -- the interpreters already exist as Pixi environments (`py311` ..
  `py315`), and a profile names exactly one (`environment = "py"`). Because the
  wheel is abi3 (`pyo3` feature `abi3-py311`), one wheel per platform/arch covers
  every interpreter; the matrix is platforms.
