---
id: TASK-66
title: Move scripts into tools, a narthex app for repository automation
status: Done
assignee: []
created_date: '2026-12-18T00:00:00Z'
updated_date: '2026-12-18T00:00:00Z'
labels:
  - python
milestone: m-0
dependencies: []
documentation: []
priority: low
type: task
ordinal: 66000
---

# Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`scripts/` is this repository's automation — `_paths`, `backlog_docs`,
`workflow_tasks`, `workflow_run_lint`, the release builders, `_lib/docs_render` and
`_lib/check_crossgrain_docs` — plus `scripts/tests/`. It is a flat package with no
manifest of its own, found only because the working directory is the repository root.
Move it to `tools/` as a first-class Python package with a `src/` layout and `tests/`,
following the packaging convention of `packages/narthex`, and make `tools/src/` a
**narthex application**: the automation commands are narthex commands, dogfooding the
framework they gate.

**Adapters come in through `Depends`.** The house pattern already exists in
narthex-tools (`toolchain: ToolchainPort = Depends(get_toolchain)`); tools uses it
heavily. For Crossgrain: a `CrossgrainPort` protocol, a `SubprocessCrossgrain`
adapter (today's `_run(["crossgrain", ...])`), optionally an in-process
`ApiCrossgrain`, and a `get_crossgrain(ctx)` provider the commands take. Tests fake
it with `run(app, "...", replace={get_crossgrain: fake})` instead of monkeypatching
subprocess. Guardrail: inject only things with a swap/fake story (external processes,
APIs); pure helpers (path math, formatting) stay plain functions.

**Import linting ships with it.** `tools/pyproject.toml` carries
`[tool.importlinter]` in house style (`exclude_type_checking_imports = true`):

- direction: `layers = ["narthex_repo", "narthex"]` — "tools may depend on narthex,
  never the reverse", mirroring narthex-tools;
- the DI boundary: `commands` and `adapters` as sibling layers (neither imports the
  other) with `providers` as the one place that wires ports to implementations, so a
  handler physically cannot import a concrete adapter;
- under the split variant below, additionally: `forbidden` — the CI plumbing modules
  never import `narthex`.

A crossgrain `imports` task runs `lint-imports --no-cache` on the new manifest and
joins the root `python-imports` depends. The ruff companion moves with it:
`known-first-party` swaps `"scripts"` for the new module name.

**Wiring.** Root crossgrain tasks that said `python -m scripts.X` say
`python -m narthex_repo.X` with the package on the path (task `env` or pytest
`pythonpath` — no new dependency, so **no `pixi.lock` regeneration**). Also: `inputs` globs,
the ruff format paths, `_paths.ROOTS`/`python_files`, the `AGENTS.md` directory table,
and the `../../scripts/_lib/check_crossgrain_docs.py` invocations in the two package
manifests. Workflow YAML files do not change: every `run:` stays exactly
`pixi run --locked -e <env> crossgrain run <task>` (the `workflow-run-lint` contract).

**Tradeoff accepted (all-in variant).** Today `scripts/` imports zero narthex: the
layer that tests the framework does not run on it. Making tools a narthex app couples
them — a broken `narthex` import breaks the automation too. The blast radius is
modest (pytest already imports narthex; ruff, pyflakes and vale are static and
keep working), and the alternative — keeping `workflow_run_lint`/`workflow_tasks`
framework-free behind a `forbidden` contract — is the split variant, noted above as
an amendment if the coupling bites.

**Decisions assumed here, amend before starting if you disagree:** module name
`narthex_repo`; the all-in variant (no framework-free plumbing); independent of
TASK-65 (either may land first).
<!-- SECTION:DESCRIPTION:END -->

# Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `tools/` holds a `pyproject.toml`, `src/narthex_repo/` and `tests/`; `scripts/` is gone and `git ls-files` shows no tracked file under it
- [x] #2 Every root crossgrain task that ran a scripts module now runs `narthex_repo` with the package importable, and no workflow YAML changed
- [x] #3 `pixi.toml` and `pixi.lock` are untouched (no lock regeneration, no handoff)
- [x] #4 The app's commands take external adapters as `Depends` ports — `CrossgrainPort` wired through `get_crossgrain` — and a test fakes the port through `run(..., replace=...)`
- [x] #5 `[tool.importlinter]` carries the direction contract and the commands/adapters sibling contract, runs from a crossgrain `imports` task wired into root `python-imports`, and fails if narthex imports the tools package
- [x] #6 `known-first-party`, `_paths.ROOTS`/`python_files`, ruff format paths, the `AGENTS.md` table and the two `check_crossgrain_docs` invocations are updated; rumdl, vale and alint are clean
- [x] #7 `repo-script-test` runs `tools/tests` (keeping the isolock-storage ignore) and passes; the full gate is green
<!-- AC:END -->

# Reconciliation

Independent of TASK-65. Designed in review on 2026-12-18 (Depends ergonomics thread);
implemented the same day; its pull request carries the full gate.

Implementation notes beyond the description:

- The `commands | adapters` sibling contract is in `tools/pyproject.toml` as
  written, but import-linter reads layers transitively, so the sanctioned chain
  `commands -> providers -> adapters` would always break it. The provider
  therefore never imports an adapter: `get_crossgrain` reads a wiring slot that
  the composition root (`narthex_repo.app`, imported by every entry point) fills
  with `SubprocessCrossgrain`. A second sibling contract,
  `providers | adapters`, keeps the wiring where it is. All four contracts were
  proven: green as committed, and every one breaks when `narthex` imports
  `narthex_repo`.
- Crossgrain task `env` overlays `PYTHONPATH = "tools/src"` (the engine copies
  the environment and updates, without `$VAR` expansion), so it is relative to
  the task's cwd; pytest paths come from the root `pythonpath`. Tasks whose
  children spawn their own Python -- the eight `workflow_tasks` operations,
  whose suites start pytest and the conformance servers in subprocesses --
  cannot use the overlay: it would replace the activated `PYTHONPATH` those
  children inherit. They run through a `python -c` bootstrap that prepends
  `tools/src` to the path that is already there, and report a failed suite as a
  GitHub Actions annotation. The package `docs-check` tasks need narthex as
  well, so their env lists the package roots beside `tools/src`.
- New root task `repo-imports` runs `lint-imports --no-cache
  tools/pyproject.toml` with both roots joined by `os.pathsep`, and joins
  `python-imports`.
