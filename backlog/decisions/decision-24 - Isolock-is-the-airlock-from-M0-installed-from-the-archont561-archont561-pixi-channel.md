---
id: decision-24
title: >-
  Isolock is the airlock from M0, installed from the archont561/archont561 pixi
  channel
date: '2026-12-03T23:44:10Z'
status: accepted
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
narthex needs a hermetic dependency airlock from the start. Isolock 0.1.0 (Archont561/isolock) is the author's own tool: content-addressed storage, reviewed pins, lockfile plans, offline materialization of a pixi environment, and a loopback proxy for Conda, PyPI, npm and Cargo. Its release workflow publishes a conda package to the prefix.dev channel archont561/archont561, which is already the first entry in the channels list of the author's other pixi manifests. An anonymous request to the channel URL returned 404 on 2026-12-03, so readability outside the author's environment is unconfirmed.
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
narthex uses isolock from M0, not from M3. pixi.toml lists <https://prefix.dev/archont561/archont561> before conda-forge in [workspace] channels, and an airlock feature pins isolock = "=0.1.0"; the default environment includes that feature. isolock.toml, isolock.ingest.json and .isolock/plans/*.lock are committed from the start; .isolock/cas/, .isolock/profiles/, .isolock/transport/ and originals/ are ignored. M0 also adds a `tools/airlock/` task group and `.github/workflows/isolock.yml`, with a plan guard on pull requests and ingestion only on `workflow_dispatch`. The first profile is dev on linux-64 with provider = "pixi", on the smallest environment that runs the checks.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
Every artifact in the selected environment needs a reviewed pin, because isolock never resolves a version or fills the manifest in. Profile materialization is tested only on linux-64, so macOS and Windows developers use pixi install --locked. narthex is isolock's first external consumer, at 0.1.0. The offline path depends on reviewed isolock and pixi seed pins in isolock.toml. If the 0.1.0 conda package is not on the channel, the solve fails and the binary is seeded as a reviewed artifact instead.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
Seed a reviewed standalone binary only, with no pixi dependency: rejected, because a pinned pixi dependency is simpler on the connected path. Defer isolock until the Rust workspace exists at M3: rejected by the author on 2026-12-03.
<!-- SECTION:ALTERNATIVES:END -->
