---
id: decision-25
title: Isolock is the only airlock; no second environment packer
date: '2026-12-03T23:44:10Z'
status: accepted
---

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
