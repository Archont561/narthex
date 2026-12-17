---
id: decision-4
title: Name the project, CLI and packages narthex
date: '2026-12-03T22:58:31Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
forge is taken on crates.io, PyPI and npm. narthex is free on all three. The GitHub accounts narthex and narthex-dev are taken, but the repository can live under the author's account. An existing Narthex CLI (a password-recovery dictionary generator, 214 stars) and a church real-estate business at narthex.com exist.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
narthex is the base name for the repository and all packages. Monorepo: Archont561/narthex. Binary and toolchain CLI: narthex. Crates: narthex, narthex-core, narthex-macros, later narthex-py. Python: narthex on PyPI. npm: @narthex/* when the TypeScript face exists. Config file `narthex.toml`, environment prefix `NARTHEX_`, telemetry namespace `narthex.*`, lint suppression comment `# narthex: ignore[RULE]`.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
The six design notes must be renamed from forge to narthex. The telemetry namespace, suppression comment, environment prefix and config file name are fixed before publishing. Search results will mix in the existing Narthex CLI; a trademark search in classes 9 and 42 is still needed.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
triune, trunnion, turnbuckle, limbeck, calcine (free on all three registries). GitHub organisations narthex-labs or narthex-oss (not needed now).
<!-- SECTION:ALTERNATIVES:END -->
