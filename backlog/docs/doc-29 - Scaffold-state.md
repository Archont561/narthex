---
id: doc-29
title: Scaffold state
type: status
---

# Scaffold state

This records the repository's current layout and automation after the implementation
move, task-runner migration, the split into the `narthex` runtime and `narthex-tools`
developer distributions, and the Rust-backed 0.2 line. The earlier Python-only and
layout decisions remain in decision-27 (superseded), decision-28, TASK-61, and TASK-64.

## Verification

The authoritative results for a checkout are its pull-request checks: `validate / gate`,
docs, goldens, and the Python 3.11 and 3.13–3.15 compatibility jobs. The local commands below
are the reproducible entry points; a historical result in this document is not a
substitute for a current CI run.

| Check | Command | What it proves |
| --- | --- | --- |
| Repository gate | `pixi run --locked -e lint crossgrain run check` | Formatting, policy, Python lint/types/imports, docs, release metadata, Rust checks, and parity |
| Runtime tests | `pixi run --locked -e py crossgrain run narthex:test` | The Python runtime suite and its native differential tests |
| Tools tests | `pixi run --locked -e py crossgrain run narthex-tools:test` | The developer CLI suite and its renderer/codec contracts |
| Import contracts | `narthex:imports`, `narthex-tools:imports`, and `repo-imports` | The runtime/tools/repository dependency boundaries |
| Documentation | `pixi run --locked -e lint crossgrain run docs-check` and `npm run build --prefix docs` | Generated-document freshness and the static site build |
| Release metadata | `NARTHEX_RELEASE_TAG=v0.2.0 pixi run --locked -e py crossgrain run narthex:check-tag` | The tag plus Python, Pixi, Cargo, Crossgrain, and dependency-bound agreement |
| Rust lock | `pixi run --locked -e lint crossgrain run rust-lock` | The committed lock matches the Cargo manifests |
| Python artifacts | build both packages, then `pixi run --locked -e py crossgrain run release-artifacts-check` | Four Python artifacts have matching metadata and pass install smoke tests |

## Current release state

The Python distributions, Pixi workspace, Cargo workspace, and inspected narthex
crates are at `0.2.0` in this checkout. The separate `narthex-repo` automation
metadata remains at `0.1.0`; example, scaffold, fixture, and historical `0.1.0`
values are intentional and are not release-version drift.

PyPI project metadata queried during reconciliation reports `0.1.0` as the latest
release for both Python distributions. This document does not claim that `0.2.0`
has been published. The crates.io registry state was not verifiable from this
workspace, so crate publication is likewise left to the tagged release workflow.

## Repository layout

```text
crossgrain.toml                  repository checks, aggregate tasks, and release units
Cargo.toml, Cargo.lock           Rust workspace and reviewed dependency resolution
crates/                          Rust engine, macros, facade, PyO3 binding, and tools
packages/narthex/crossgrain.toml runtime package tasks and artifact declaration
packages/narthex-tools/crossgrain.toml
                                  tools package tasks and artifact declaration
packages/narthex/                Python runtime source, tests, features, and reader docs
packages/narthex-tools/          Python CLI, generators, tests, and CLI features
pixi.toml, pixi.lock             environment provisioning; workspace version 0.2.0
docs/                            documentation site, tutorial, API guide, and generated pages
examples/                        independently tested Python and Rust example applications
templates/                       templates for generated repository documentation
tools/                           narthex_repo automation and its tests
backlog/                         tasks, decisions, and design notes
conformance/                     parity records and invoice conformance contract
```

The runtime and tools distributions each own a project-scoped Crossgrain manifest.
The Python runtime wheel contains the framework, its runtime templates, and the
PyO3 extension; it has no developer CLI entry point. The Python tools wheel owns
the `narthex` console script and generators and depends on the runtime. Imports
flow from tools to runtime, never from runtime back to tools.

The Rust workspace contains the portable engine, procedural and declarative macros,
the `narthex` facade, the private `narthex-py` PyO3 crate, and the `narthex-tools`
crate. The last provides the `cargo_narthex` library and `cargo-narthex` binary;
it does not claim Python's direct `narthex` command.

## Release automation

The root `crossgrain.toml` owns repository-wide checks and aggregate aliases. Pixi
provisions task environments; GitHub Actions runs the repository gate, package
tests, documentation build, and Python compatibility matrix. The tagged release
workflow checks tag ancestry and synchronized Python/Pixi/Cargo/Crossgrain metadata,
builds and smoke-tests the Python distributions, and publishes the Rust crates in
dependency order: `narthex-core`, `narthex-macros`, `narthex`, then `narthex-tools`.
`narthex-py` remains private and ships through Python wheels.

The release check is intentionally early: a Python/Cargo version mismatch must fail
before any publication job starts. The Rust tools crate has its own description and
README, including checkout and registry-install instructions, and its publication
is covered by the same tag/version and registry-state checks as the other crates.

## Generated files and historical records

Root and package Markdown is rendered from `templates/`; edit the template and run
`docs-generate`, then verify with `docs-check`. Isolock plans and ingest manifests
are derived artifacts: regenerate them through the repository workflow rather than
hand-editing their contents.

Historical `0.1.0` publication evidence remains in TASK-28 and TASK-45 with its
date and scope. It is not current `0.2.0` release evidence. Decision-27's Python-only
rationale is preserved as superseded history; decision-28 and the current per-task
reconciliation notes describe the implementation now in the tree.
