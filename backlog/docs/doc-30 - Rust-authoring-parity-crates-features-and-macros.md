---
id: doc-30
title: 'Rust authoring parity: crates, features, and macros'
type: specification
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
---

# Rust authoring parity: crates, features, and macros

A Rust author gets the same *experience* as a Python author: one declaration,
every surface, no drift. The syntax necessarily differs — Rust has no function
reflection — but the concepts, the names and the guarantees do not. The
guarantee is mechanical: the macros and the builder emit the same IR
(TASK-36), and the goldens arbitrate byte for byte (TASK-37, decision-28).

## 1. The parity table

| Python author today | Rust author gets |
| --- | --- |
| `from narthex import App, Option, Argument, Depends` | `use narthex::{App, Option, Argument, Depends};` — one crate, same names (doc-21's three-names rule carries) |
| `@app.cmd def invoice_list(...)` | `#[app]` / `#[commands]` / `#[command]` **or** the builder — both expand to the same IR |
| console script `narthex` shipped by Python `narthex-tools` | a `cargo-narthex` **binary** shipped by the Rust `narthex-tools` crate, invoked as `cargo narthex`; no direct Rust `narthex` command |
| entry point calls into the runtime | `fn main() -> ExitCode { narthex::run::<MyApp>() }` (TASK-35) |
| `narthex.testing.run(app, *argv)` | `narthex::run_with` under `cli`: same pipeline, buffers instead of a terminal |
| extras (`pip install narthex[agents]`) | cargo features (section 4) |

## 2. Crate responsibilities

| Crate | Kind | Responsible |
| --- | --- | --- |
| `narthex-core` | lib; `serde_json` and optional `rmcp` | The portable engine: IR types and validation (doc-19, TASK-30), tokenizer and binder (doc-18, TASK-31), help and errors (TASK-32), renderers (TASK-33), policy/DI/middleware/pipeline and the Host trait (TASK-34) |
| `narthex-macros` | proc-macro lib | Authoring over *signatures*: `#[app]`, `#[commands]`, `#[command]`, `#[option]`, `#[argument]`, doc comments as summaries, `Schema` derive, trybuild compile-fail fixtures (TASK-36) |
| `narthex` | lib — the metacrate | The one crate a Rust author depends on: re-exports engine and macros (serde-style), owns the builder and `run()` (TASK-35), the `cli` feature, and the declarative macros (section 6) |
| `narthex-tools` | lib + binary | The `cargo_narthex` library and `cargo-narthex` command (`cargo narthex`) written *as a consumer* of `narthex` — dogfood, living example, automation host (TASK-68); no direct Rust `narthex` command |
| `narthex-py` | cdylib, `publish = false` | The PyO3 seam: `run(ir, argv, host)`, the Python Host, the Tokio/asyncio bridge (TASK-39); ships as wheels, never a crate (TASK-38) |

### 2.1 How the four go out (TASK-38)

`narthex-core`, `narthex-macros`, `narthex` and `narthex-tools` reach crates.io
from `release.yml` on a `v*` tag, by trusted publishing: no token is stored, the job
trades its OIDC identity for one that expires with it, and the crates.io
configuration names the repository, the workflow file and the environment —
`crates`. The environment name is load-bearing and a lint rule holds it, because
a rename fails at the next tagged release rather than in the pull request that
made it.

The publish itself is `narthex_repo.workflow_tasks crates-publish`, and its
rules are the ones a release cannot afford to discover late:

- **The tag and the workspace version must agree.** A tag may not ship a
  different workspace version.
- **The order is the dependency order** — `narthex-core`, then
  `narthex-macros`, then the facade, then the developer-tools crate — because
  `cargo publish` verifies a crate against the registry it will live in.
- **The index lags, so the retry waits.** A dependent crate that cannot resolve
  its requirement yet is retried; a refused token is not, and fails at once
  with cargo's own words.
- **A version already on the registry is skipped**, so re-running an
  interrupted release finishes it instead of failing on its own success.

What the archives *are* is answered far earlier, because a rehearsal never
publishes and a first tag would otherwise be the first build of them. The
`rust-package` leg (`narthex_repo.crates_package`, in the gate's check list)
packages each of the four with `cargo package --no-verify` and reads every
archive back: the README travels inside it, the manifest names the workspace
version, the description and the licence crates.io requires are present, no
dependency still carries its `path` (a `.crate` is resolved against the
registry), and `narthex-py` still refuses the registry. Two facts shape how it
runs. `cargo package` *resolves* a packaged manifest against the registry before
it writes the archive, and between releases the registry holds no 0.2.0 of
these crates, so each crate is packaged with `crates-io` patched at this tree —
the same sources, at the versions the tag would send; `--offline` cannot stand
in for that. And `--no-verify` leaves the archive's own *build* to
`cargo publish`, which is the step the registry asks for, in dependency order,
with the retry above waiting for the index.

`narthex-py` stays `publish = false`: the wheel is the Python delivery.
`narthex-tools` has `publish = true` and is included in the release set after
the facade; enabling that flag alone still does not publish a version or invoke
the release process.

## 3. The file tree

```text
Cargo.toml                    workspace: members = ["crates/*"], workspace.dependencies,
                              workspace.package, workspace.lints
deny.toml                     dependency policy; security.yml sweeps it
crates/
├── narthex-core/src/
│   ├── lib.rs                the seam; modules land as tasks land
│   ├── ir/                   IR types + validation            (TASK-30)
│   ├── argv/                 tokenizer + binder              (TASK-31)
│   ├── help/                 help + usage-error rendering    (TASK-32)
│   ├── output/               table, TSV, JSON, pipe detection (TASK-33)
│   ├── pipeline/             policy · DI · middleware · executor (TASK-34)
│   ├── host.rs               Host trait: call / provide / ask, Cx
│   └── failure.rs            Failure kinds ↔ exit codes      (decision-7)
├── narthex/src/
│   ├── lib.rs                pub use narthex_core::*; macro re-exports
│   ├── macros.rs             the nine declarative macros      (TASK-69)
│   └── cli.rs                #[cfg(feature = "cli")] run(), run_with_args(),
│                               run_with(), Native,
│                               ExitCode, argv entry; tests use the same pipeline
├── narthex-macros/src/       #[app] #[commands] … + Schema   (TASK-36)
│   └── tests/ui/             trybuild compile-fail fixtures
├── narthex-tools/src/        [[bin]] name = "cargo-narthex"   (TASK-68)
│   ├── main.rs               Cargo argv shim; run_with_args::<ToolsApp>()
│   ├── app.rs                ToolsApp — exercises the API like a third party
│   └── commands/             check, clientgen, … (ported from Python cli/ over time)
└── narthex-py/src/           run(ir, argv, host) + Host + bridge (TASK-39)
```

The dependency direction points inward only: `narthex-tools → narthex →
(narthex-core, narthex-macros)`, `narthex-py → narthex-core`. Nothing in
`narthex-core` ever names a feature of the metacrate.

## 4. The `cli` feature

```toml
[features]
default = ["cli", "macros"]   # zero config = the Python-parity experience
cli = []                      # the executable face: run(), run_with_args(),
                              # run_with(), ExitCode, the argv entry (doc-18),
                              # and the completions entry
macros = ["dep:narthex-macros"]
```

- **Default on.** `narthex = "0.2"` behaves like `pip install narthex`: declare,
  `fn main`, done. `default-features = false` is the embedder's opt-out — a host
  that drives the pipeline with its own loop, or an MCP-only consumer, does not
  pay for process plumbing.
- **One rule.** `cli` may use the core's parser; the core never depends on the
  metacrate or its features. The seam stays one-directional, the same way
  decision-28 keeps Python and Rust apart.
- The feature boundary is drawn as `run()` is born (TASK-35), not retrofitted
  afterwards (TASK-67).

## 5. The `narthex-tools` binary

`crates/narthex-tools` provides the Rust side of the developer tools without
claiming Python's command. The Python package ships the direct `narthex`
console script; the Rust crate ships `[[bin]] name = "cargo-narthex"`, so
`cargo install narthex-tools` provides `cargo narthex`. There is deliberately
no direct Rust `narthex` command, avoiding an executable collision between the
two distributions.

Two deliberate choices:

1. **`publish = true` and an explicit release entry.** The crate is published
   after `narthex` in TASK-38's release set, with its own description, README,
   and install documentation. The flag alone does not publish a version; the
   normal tagged release invocation and registry checks remain required.
2. **Written as a consumer.** The binary depends on `narthex` with `cli` and
   uses only the public surface — if the authoring API is awkward, the dogfood
   shows it before anything reaches crates.io. It is also TASK-38's "Rust
   example app passes the unmodified suite" as a living instance.

## 6. The macro split

Rust has no reflection, so the dividing line is mechanical:

> Anything that reads a function signature, types or `///` comments is a
> proc-macro. Anything that is sugar over expressions and literal token shapes
> is `macro_rules!`.

| Where | What |
| --- | --- |
| `narthex-macros` (procedural) | `#[app]`, `#[commands]`, `#[command]`, `#[option]`, `#[argument]`, `Schema` derive — TASK-36, with trybuild fixtures whose errors point at the author's code |
| `narthex` (declarative, `src/macros.rs`) | `cli_main!` (under `cli`), the failure constructors (`usage_error!`, `refused!`, `not_found!`, `conflict!`), the IR data sugar (`ir!`, `option!`, `argument!`), and `assert_run!` over `run_with` — TASK-69 |

With the default features, the metacrate exports nine declarative macros. The
former interim command spelling was removed because TASK-36 is already Done;
the builder and attribute-macro APIs remain available.

Rules that keep the split honest:

- Every macro is a **thin expansion** over a real function or builder call; the
  API underneath works without any macros at all (embedder rule).
- `ir!` emits contract-1 data: a golden test asserts it is byte-identical to
  the builder's output, exactly as TASK-36 demands of the proc-macros.
- Declarative macros never attempt signature parsing — that is the
  proc-macro's job, and a token-munching reimplementation would produce worse
  errors than the derive path.

## 7. Sources

decision-28 (direction and seam), doc-13 (one runtime, three authoring
experiences — including the checked `Host` trait sketch), doc-19 (the IR),
doc-20 (the Python promise this mirrors), doc-12 (clifacet as prior art, not a
dependency), TASK-34, TASK-35, TASK-36, TASK-38, TASK-39.
