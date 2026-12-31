---
id: m-6
title: "M6 Release readiness and reconciliation"
---

# Description

Track the remaining work to make the 0.2.0 release reproducible and its claims
supported by current evidence. This is a reconciliation milestone, not a claim
that release work is complete. It supplements, rather than reassigns,
TASK-38 through TASK-42, TASK-71, and TASK-78 through TASK-80.

# Scope decisions required

- [x] Decide whether 0.2.0 promises Linux-only delivery or Linux, macOS, and
  Windows wheels on x86_64 and arm64; align TASK-41, the release workflow, and
  the artifact inspector with that choice. **Decision:** the cross-platform
  matrix remains required; the implementation work is still open.
- [x] Decide whether a missing native extension may use a Python fallback.
  Reconcile TASK-41 AC#3 with TASK-80, TASK-40, and TASK-71. **Decision:** no
  fallback; the native extension is required, consistent with TASK-80.
- [x] Decide whether the Tokio/asyncio bridge and native launcher/startup
  budget are required for this release; reconcile TASK-39 and TASK-42 with
  the public scope documentation. **Decision:** both are required for 0.2.0;
  TASK-39 and TASK-42 remain open.
- [x] Decide the supported Python range and align the package metadata with
  the interpreters that are actually tested. **Decision:** Python 3.11 through
  3.15; metadata, documentation, and compatibility coverage still need to be
  aligned and verified.

# Reconciliation tasks

- [x] TASK-81: make parity location normalization schema-safe.
- [ ] TASK-82: make release artifact smoke tests hermetic and regenerate
  current-version evidence.
- [x] TASK-83: reconcile the strict IR reader contract.
- [x] TASK-84: reconcile native toolkit ownership and parity evidence.

# Carried-forward release work

- [ ] TASK-38: verify and complete the intended crates.io publication without
  treating `publish = true` as publication evidence.
- [ ] TASK-39: finish or explicitly scope the remaining native Host and
  Tokio/asyncio acceptance criteria.
- [ ] TASK-40: reconcile the engine selector, differential runs, and performance
  criteria with the delivered native-only path.
- [ ] TASK-41: finish the chosen wheel/platform and fallback scope.
- [ ] TASK-42: finish or explicitly scope the native launcher and startup budget.
- [ ] TASK-71: decide whether and how the superseded Python engine is removed;
  do not infer deletion from the differential reports alone.

# Release gates

- [ ] Build from current source in a clean isolated environment, without
  relying on an ambient Maturin or other build backend.
- [ ] Produce and inspect current-version artifacts for every supported
  platform and format.
- [ ] Smoke-test wheel and sdist pairs in clean virtual environments with
  declared dependencies and build requirements.
- [ ] Run parity with schema-aware location normalization, including model
  fields named `file`, `line`, and `source`.
- [ ] Reconcile current full-suite and conformance results with the release
  claims; ignored `target/` evidence alone is not sufficient.
- [ ] Verify PyPI and crates.io state separately. This milestone does not
  publish anything.

# Audit evidence to reconcile

- `tools/src/narthex_repo/parity.py`: declaration-only location normalization and
  its schema-safe regressions are implemented; current full-suite evidence is
  still a separate release gate.
- `tools/src/narthex_repo/check_distributions.py`: four-artifact and ambient
  smoke-test assumptions need review.
- `backlog/docs/doc-19 - The-IR-version-1.md` and
  `packages/narthex/src/narthex/core/serialize.py`: the strict-reader contract is
  reconciled by the Python `validate_document` validator and the native reader;
  the lightweight walkers remain a separate, version-only boundary.
- `conformance/feature-matrix.json`, `backlog/milestones/m-5 - m5-python-and-rust-feature-parity.md`,
  and TASK-78/TASK-79/TASK-80: ownership and evidence claims need reconciliation.
- `target/release-candidate-offline/` and
  `target/release-smoke-offline-current.log`: historical 0.1.0 evidence, not
  current 0.2.0 sign-off.

# Status

In Progress. TASK-81 and TASK-30 are complete; the other reconciliation tasks and
carried-forward release work remain open. Adding this milestone does not close
an acceptance criterion or make a release claim.
