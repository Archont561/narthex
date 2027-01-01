---
id: decision-25
title: Isolock is the only airlock; no second environment packer
date: '2026-12-03T23:44:10Z'
status: accepted
---

> **Amended 2026-12-31 (TASK-41).** The decision stands: one airlock, no second
> environment packer. What the amendment changes is the reading of its platform
> sentence -- macOS and Windows come under the same airlock once their profiles
> are published, rather than being out of scope permanently. See
> [the amendment](#amendment-2026-12-31-platform-coverage-is-not-the-invariant).

# Context

<!-- SECTION:CONTEXT:BEGIN -->
The author's other repositories pair two mechanisms: a developer-toolchain bundle restored from a transport branch, and an airlock for the dependency closure. For narthex the author decided on 2026-12-03 that isolock alone covers both: its pixi provider materializes one environment from pixi.lock, and its seeds provide the pixi and isolock binaries for the shell bootstrap.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
narthex carries no second environment-packing tool. There is no bundle configuration file, no generated restore script, no bundle publish workflow, no pixi feature for one, and no transport branch other than isolock's isolock/v1 in a dedicated storage repository. Policy in .alint.yml and the rules in AGENTS.md neither require nor mention one. When isolock's own workflow is adapted, the steps that restore a developer bundle and call a restored pixi under .pixi/tools/<platform>/pixi are not copied.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
One airlock, one storage repository, one bootstrap path. Nothing restores a toolchain on macOS or Windows; developers there run pixi install --locked, and hermetic CI stays on linux-64. The cold path is a checksum-verified standalone isolock archive, then isolock fetch, isolock sync --locked --offline and the activation script; or sh .isolock/bootstrap.sh --offline, which needs POSIX sh and sha256sum or shasum.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Keep a developer-toolchain bundle for macOS and Windows alongside isolock: rejected by the author, who wants no trace of a second tool.
<!-- SECTION:ALTERNATIVES:END -->

# Amendment (2026-12-31): platform coverage is not the invariant

TASK-41 asks for wheels on Linux, macOS and Windows, x86_64 and arm64, and for the
installed package to pass the suite on each. The consequence written above -- "Nothing
restores a toolchain on macOS or Windows; developers there run `pixi install --locked`,
and hermetic CI stays on linux-64" -- was true of the tree that existed then. Read as a
permanent limit it would make that matrix unsatisfiable without a second packer, which is
the one thing this decision forbids.

The distinction the original text did not draw: a second **packer** is a second mechanism
(a bundle file, a generated restore script, another transport branch, a Pixi feature that
packs an environment). A second **platform** is not. Isolock's schema already carries
per-platform tools and seeds, so publishing a profile for macOS is the same airlock over
more platforms, not another airlock. This amendment writes that down.

## The amended decision

1. A profile may declare platforms beyond `linux-64` (`platforms = [...]` in
   `isolock.toml`), and every declared platform must carry its own seed entries for the
   tools it needs -- the `isolock` and `pixi` binaries for that platform, pinned by digest
   exactly like the Linux ones. The existing `linux-64` digests are unchanged.
2. Publication stays one path: `isolock-plan` derives
   `.isolock/plans/<profile>-<platform>.lock`, `isolock.yml` publishes payloads per
   registry, then the profile per `(profile, platform)`. The `platform` input of
   `isolock.yml` and `ISOLOCK_PLATFORM` in the plan workflow name a platform; they are
   parameters, not constants.
3. Until a platform's profile is published, a developer there restores with
   `pixi install --locked`, as this decision originally said. That platform is *not*
   covered by the airlock, and the release matrix must not claim it is.
4. What remains forbidden is unchanged: any second environment-packing tool, any bundle
   configuration file, any generated restore script, any transport branch other than
   `isolock/v1`, and any task that reaches a channel for a tool on first use.

## What the amendment costs

- Hermetic CI stops being a property of `linux-64` alone: every platform in the release
  matrix either restores from a published profile or is declared
  `pixi install --locked`.
- Each added platform multiplies the payload review -- seeds for the `isolock` and `pixi`
  binaries, wheel-repair tools inside the closure (`auditwheel`/`patchelf` on Linux,
  `delocate` on macOS, `delvewheel` on Windows), and a `rust-std` for every target that
  is not the host's.
- The store is still one: `isolock/v1` holds the union of the profiles, so publishing the
  pins once fills every profile's closure, as it already does for `dev`, `lint` and
  `gherkin`.
- If extending platform coverage turns out to need a second mechanism after all, that is
  a new decision, not another edit to this one.
