---
id: doc-29
title: Scaffold state
type: status
---

# Scaffold state

This records the repository's current layout and automation after the implementation
move, task-runner migration, and split into the `narthex` runtime and `narthex-tools`
developer distributions. The earlier Python-only and layout decisions remain in
decision-27, TASK-61, and TASK-64.

## Verification

| Check | Command | Current result |
| --- | --- | --- |
| Task graph | `pixi run --locked -e lint crossgrain validate` | valid: 4 projects, 63 tasks |
| Repository gate | `pixi run --locked -e lint crossgrain run check` | passed; 75 alint rules, formatting, docs, type, architecture, release, and dependency-audit checks passed |
| Isolock configuration | `pixi run --locked -e lint crossgrain run isolock-config-check` | valid schema 1 |
| Python 3.12 coverage | `pixi run --locked -e py crossgrain run python-coverage` | runtime: 1,327 passed; tools: 178 passed, 3 skipped; examples: 14 + 33; scripts: 22; Isolock: 1 |
| Python 3.11 / 3.13 | direct test suites in Pixi `py311` and `py313` environments | all passed: runtime 1,327; tools 178 passed, 3 skipped; examples 14 + 33; scripts 22; Isolock 1 |
| Package goldens | `narthex:goldens` and `narthex-tools:goldens` | runtime: 1,327 passed; tools: 178 passed, 3 skipped |
| Import contracts | `narthex:imports` and `narthex-tools:imports` | runtime: 2 kept, 0 broken; tools: 1 kept, 0 broken |
| Documentation site | `pixi run --locked -e docs crossgrain run docs:build` | generated 22 public API pages; TypeScript check and static Next.js build passed |
| Release artifacts | source-only build tasks, then `crossgrain run release-artifacts-check` | both 0.1.0 wheels and source distributions built; source archives contain `src/` plus required build metadata only; all four artifacts validated and smoke-tested |
| Release tag | `NARTHEX_RELEASE_TAG=v0.1.0 pixi run --locked -e py crossgrain run narthex:check-tag` | passed; checks package, Pixi, Crossgrain, stable-tag, and tools/runtime compatibility versions |

The repository gate reports Gherkin missing-step notices, 87 prose warnings, and
two followed redirects. These are diagnostics, not task failures. The generated
Python API pages are excluded from prose and Markdown linting because Fumero rewrites
their MDX output; the authored API guide remains checked.

The Isolock round-trip uses a disposable bare Git remote. It verifies that the first
`isolock/v1` storage commit has no parent, publishes a locked standalone test profile,
and restores the verified seed through the generated bootstrap. No live tag workflow,
GitHub Release, or PyPI publication has been attempted from this workspace. The
release workflow now verifies tag ancestry, runs the full checks and supported-version
matrix, validates all four built distributions, publishes through OIDC, and generates
GitHub Release notes from `.convco`.

PyPI trusted-publisher records for both distributions, the GitHub `pypi` environment,
package ownership/name availability, and protected-branch rules still require access
to the repository host and PyPI. This workspace has no `.git` metadata, so its
release-tag ancestry check cannot be exercised locally; the tagged workflow performs
that check in a normal checkout. These external steps remain tracked in TASK-45.

## Repository layout

```text
crossgrain.toml                  repository checks, aggregate tasks, and release units
packages/narthex/crossgrain.toml runtime package tasks and artifact declaration
packages/narthex-tools/crossgrain.toml
                                  tools package tasks and artifact declaration
packages/narthex/                runtime source, tests, features, and reader docs
packages/narthex-tools/          CLI, generators, tests, and CLI features
pixi.toml, pixi.lock             environment provisioning; workspace version 0.1.0
docs/                            Fumadocs site, tutorial, API guide, generated API pages
examples/                        independently tested example applications
templates/                       Markdown generated for the repository, not package data
scripts/                         dynamic repository checks and release validation
backlog/                          tasks, decisions, and design notes
```

The runtime and tools distributions each own a project-scoped Crossgrain manifest.
The runtime wheel contains the framework, its runtime templates, and no CLI or console
entry point. The tools wheel owns the CLI and generators and installs the `narthex`
console script; it may depend on the runtime, but the runtime never imports tools.
Both distributions target version `0.1.0`.

The root `crossgrain.toml` owns repository-wide checks and aggregate aliases. Pixi
provisions task environments; GitHub Actions runs the repository gate, package test
and golden suites, docs build, and Python 3.11/3.13 compatibility matrix. A `v*` tag
runs those checks again, validates tag ancestry and synchronized version metadata,
builds and smoke-tests all four distribution files, then performs OIDC publication
and creates release notes from the full commit history.

Setuptools writes generated egg-info beside each package's `pyproject.toml`, not under
`src/`. An sdist retains its standard root-level egg-info metadata, but the import
source tree contains no generated metadata. Resource-only template directories are
listed explicitly so setuptools includes their files without package-discovery warnings.

The root `pyproject.toml` configures repository development tools and the shared test
suite. The package manifests hold distribution metadata: `narthex` has the runtime
extras and no CLI entry point; `narthex-tools` declares the entry point and depends on
`narthex[templates,rich,agents]`. `scripts/check_tag.py` reads both package manifests
and refuses a shared release tag if their versions diverge.
