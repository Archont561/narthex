# AGENTS

This file tells an agent (and a new contributor) how this repository works. It is
generated from `templates/agents.md.j2` by `crossgrain run docs-generate`; edit the
template, not this file.

## The one entrypoint

Repository-wide tasks live in the root `crossgrain.toml`; the runtime and tools
distributions under `packages/`, the docs site, and runnable examples each own
project-scoped tasks in their `crossgrain.toml` files. All run through Pixi and
Crossgrain:

```console
$ pixi run --locked -e lint crossgrain list
$ pixi run --locked -e lint crossgrain run docs-generate
$ pixi run --locked -e lint crossgrain plan check
$ pixi run --locked -e lint crossgrain run check
```

Use the task graph rather than calling checks from hooks or CI directly. Python
scripts that consume task artifacts must read them through Crossgrain's
`TaskContext`; do not hard-code artifact paths.

## Engineering skills

Project skills live in `.agents/skills/` and are pinned in `skills-lock.json`.
Restore the checked-in skill versions after cloning:

```console
$ pixi run --locked -e docs npm ci
$ pixi run --locked -e docs npm run skills:install
```

Use them when the task fits:

- `bdd-scenarios` for behavior-focused Gherkin scenarios.
- `tdd` for incremental, test-first implementation.
- `clean-code-principles` for proportionate design reviews; favor clarity and avoid speculative abstractions.

## Language

English only: prose, identifiers, commit messages, comments, and docs. No Polish
names, no Polish text, no mixed-language identifiers.

## The gates

| What | Task | What green means |
| --- | --- | --- |
| Python static | `python-lint` | pyflakes silent, rude "All checks passed", mypy at its baseline |
| Repository tests | `python-test` | Narthex tests, examples, script tests, and the Isolock round-trip are green |
| Runtime tests | `narthex:test` | Framework tests and runtime scenarios are green |
| Tools tests | `narthex-tools:test` | CLI tests and CLI scenarios are green |
| Example tests | `examples:test` | invoice and wrapper example tests are green |
| Goldens | `narthex:goldens`, `narthex-tools:goldens` | runtime and CLI recorded answers match byte for byte |
| Isolock transport | `isolock-local-test` | a local orphan ref publishes and restores a profile |
| Repo policy | `check` | alint, formatting, Gherkin, Actions, links, docs all pass |
| Fumadocs site | `docs:build` | the Node 22 site typechecks and exports static HTML |

## Where things live

| Path | What it is |
| --- | --- |
| `crossgrain.toml` | repository-wide task graph, release unit, and artifact declarations |
| `package.json`, `package-lock.json` | npm-workspace root for `backlog.md`, the Skills CLI, and the docs site |
| `.agents/skills/`, `skills-lock.json` | pinned BDD, TDD, and clean-code agent skills |
| `packages/narthex/crossgrain.toml` | runtime tests, coverage, build, import, and docs tasks |
| `packages/narthex-tools/crossgrain.toml` | CLI tests, coverage, build, import, and docs tasks |
| `packages/narthex/` | published framework runtime; owns its implementation, tests, features, and runtime templates |
| `packages/narthex-tools/` | published developer CLI and client generators; imports the runtime, never the reverse |
| `examples/crossgrain.toml` | project-scoped test tasks for the invoice and wrapper examples |
| `examples/` | runnable example applications, tested as a separate workspace project |
| `isolock.toml` | the Linux x86-64 development profile and Git storage ref |
| `isolock.ingest.json` | the reviewed pins of the locked closure: cargo, conda and PyPI artifacts plus the two bootstrap seeds |
| `SECURITY.md` | private vulnerability reporting guidance |
| `CODE_OF_CONDUCT.md` | expected behavior, enforcement, and reporting route |
| `packages/narthex/src/narthex/` | the runtime framework; its built-in templates ship beside their renderers |
| `packages/narthex/features/` | runtime Gherkin scenarios |
| `packages/narthex/tests/` | runtime unit and scenario tests, and runtime goldens |
| `packages/narthex-tools/src/narthex_tools/cli/` | the developer CLI, client generators, and CLI-owned templates |
| `packages/narthex-tools/features/` and `packages/narthex-tools/tests/` | CLI scenarios, tests, and tool goldens |
| `docs/` | Fumadocs site; canonical tutorial and API reference live under `docs/src/content/docs/` and are the only site pages in the Python sdist |
| `conformance/` | the cross-cutting golden contract |
| `templates/` | templates for generated repository docs and policies; ship nowhere |
| `tools/` | the `narthex_repo` package: Python helpers for dynamic checks and nontrivial repository logic, plus the app its automation commands run on; simple commands live in the Crossgrain manifests |
| `backlog/` | tasks, decisions, design notes |
