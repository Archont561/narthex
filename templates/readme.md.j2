# narthex

*A CLI framework where the app is the source of truth.*

Declare a typed function. Get a command, its help, its `--json` machine surface,
and the MCP tool an agent calls. One declaration, many surfaces, no drift
between them.

```python
from narthex import App, Option

app = App("demo", help="A demo.")

@app.cmd
def invoice_list(*, state: str = Option("open", help="Which invoices")):
    """List invoices."""
    return [{"id": 1, "state": state}]
```

`invoice_list` is now a subcommand with `--state`, a `--json` output mode, shell
completion, and an MCP tool. Nothing was written twice, so nothing can disagree.

## Scope

Commands for terminals, and MCP tools for agents. **No HTTP surface** — this is
not a web framework, and it will not grow one. If a service needs to answer over
the network, narthex is the wrong tool and will say so.

## Status

The checkout is the 0.2.0 Rust-backed development line. Python remains the
authoring and reflection layer; the portable engine lives in `crates/` and is
reached through PyO3. Rust authors can use the `narthex` crate and the
`cargo-narthex` developer command. Released distributions may be earlier, so
check the registry for the version you install.

0.2 moves the core from Python into a Rust workspace behind PyO3, superseding
the Python-only 0.1 line. See the [CHANGELOG](CHANGELOG.md) for the 0.2 change
set and the [0.1 to 0.2 migration guide](docs/src/content/docs/how-to/migrate-0.1-to-0.2.mdx)
for what a 0.1 install must do to upgrade.

What exists has tests. What does not exist is listed as missing rather than
described as planned.

## The repository

| Path | What it holds |
| --- | --- |
| `packages/narthex/` | published runtime framework, tests, features, and runtime templates; no CLI implementation |
| `packages/narthex-tools/` | separately packaged developer CLI and code generators; provides `narthex` and depends on the runtime |
| `crates/` | Rust workspace: portable engine, macros, facade, PyO3 binding, and Rust developer tools |
| `Cargo.toml`, `Cargo.lock` | Rust workspace manifests and the reviewed dependency resolution |
| `examples/` | runnable invoice and wrapper apps, with their own Crossgrain test orchestration |
| `docs/` | canonical tutorial and API reference plus the Fumadocs site; the Python sdist ships only the Markdown |
| `crossgrain.toml` | repository-wide task graph, artifacts, and fixed version units for both distributions |
| `packages/narthex/crossgrain.toml` | runtime tests, coverage, import contract, and build tasks |
| `packages/narthex-tools/crossgrain.toml` | CLI tests, coverage, import contract, and build tasks |
| `examples/crossgrain.toml` | project-scoped tests for the runnable examples |
| `package.json`, `package-lock.json` | npm-workspace root for Backlog.md, the Skills CLI, and the docs site |
| `.agents/skills/`, `skills-lock.json` | pinned BDD, TDD, and clean-code guidance for agents |
| `isolock.toml` | the Linux x86-64 developer profile and orphan Git storage ref |
| `isolock.ingest.json` | reviewed Isolock and Pixi bootstrap seed pins |
| `.github/workflows/isolock.yml` | manual publication of reviewed dependency payloads and a locked Isolock profile |
| `SECURITY.md`, `CODE_OF_CONDUCT.md` | vulnerability reporting and community expectations |
| `templates/` | generated repository docs and policies; edit the templates, then run `docs-generate` |
| `tools/` | the `narthex_repo` package: Python helpers for dynamic checks and artifact-producing tasks, and the app its automation commands run on |
| `backlog/` | tasks, decisions, design notes |
| `conformance/` | cross-surface parity records and the invoice conformance contract |

The framework's own Jinja templates ship **inside** the wheel, next to the code
that renders them, under `packages/narthex/src/narthex/**/templates/`. CLI
scaffolds and clients ship in
`packages/narthex-tools/src/narthex_tools/adapters/templates/`. The root `templates/`
directory is different: it renders this repository's Markdown and ships nowhere.

## Working on it

Use Crossgrain as the task entrypoint and Pixi to provision the environment:

```console
$ pixi install --locked
$ pixi run --locked -e lint crossgrain list
$ pixi run --locked -e lint crossgrain run docs-generate
$ pixi run --locked -e lint crossgrain run check
$ pixi run --locked -e docs crossgrain run docs:build
$ pixi run --locked -e py crossgrain run narthex:test
$ pixi run --locked -e py crossgrain run narthex-tools:test
$ pixi run --locked -e py crossgrain run examples:test
$ pixi run --locked -e py crossgrain run python-test
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup and commit rules, and
[AGENTS.md](AGENTS.md) for the map an agent should read first. Review
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community expectations and
[SECURITY.md](SECURITY.md) for vulnerability-reporting guidance.

## Install

Narthex has two Python distributions. Install `narthex` when your app needs the
runtime framework; that package does not include the developer `narthex` command.
Install `narthex-tools` for the command, scaffolding, checks, and client generators.
The tools distribution depends on the runtime and installs the extras its commands
need, so this one install is enough for both:

For a runtime-only app:

```console
$ python -m pip install narthex
```

For the developer command (which also installs the runtime):

```console
$ python -m pip install narthex-tools
$ narthex --help
```

The distributions have separate package names but share a release version.

For Rust development from this checkout, run the developer command with:

```console
$ cargo run -p narthex-tools -- --help
```

The tagged release process publishes the Rust crates with the workspace version.
Once the matching release is available, `cargo install narthex-tools` provides
`cargo narthex`; see [the Rust tools README](crates/narthex-tools/README.md).

## License

MIT.
