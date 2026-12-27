---
id: doc-32
title: 'Rust crates: what to adopt, what to build'
type: guide
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
---

# Rust crates: what to adopt, what to build

Third-party crates reduce the risk of redundant implementation — but only when
they survive three filters. This note records the research (clifacet's locked,
CI-proven pins as evidence; doc-12 and doc-13 as prior review) and the verdict
per area of `narthex-core` and its satellites.

## 1. The three filters

1. **The goldens decide.** narthex output is byte-exact against Python
   (TASK-29, TASK-37). A crate whose output *differs* from Python's does not
   share work — it creates a second behavior. For some areas that makes
   building the correct choice and adoption the trap.
2. **The airlock applies.** Every crate enters through `Cargo.lock`, passes
   `deny.toml` (licenses, bans, sources) and `rust-audit`/`rust-deny` in
   `security.yml`, and is managed afterwards by Renovate's cargo group.
3. **House style.** A `WHY` comment in `Cargo.toml` naming the decision or
   task; feature-gated when not universal — the base crate stays deliberately
   tiny (doc-12's clifacet lesson).

## 2. Adopt

| Area | Crate | Evidence and reason |
| --- | --- | --- |
| MCP server loop (JSON-RPC, stdio, progress) | `rmcp` (official MCP SDK for Rust) | clifacet locks `rmcp 3.11.0` (`server`, `transport-io`) behind a green CI. Tool-schema *derivation* stays ours (from the IR); the wire loop is specification, not invention. Feature-gate `mcp` in core |
| Tokio ↔ asyncio bridge | `pyo3-async-runtimes` + `tokio` (`rt` features only) | doc-13 checked both against current docs on 2026-12-03; TASK-39's ACs (no blocking, futures drained) are what this pair does. tokio with defaults off is the pluggable-executor pattern |
| Settings files (TOML) | `toml_edit` (`default-features = false`, `parse`) | A value's span reports the error at the line it was written on; `tomllib` names the key, Rust should name the line. Parse-only features keep it small. clifacet pins `0.25.17` |
| Terminal width and tty | `std::io::IsTerminal` (std) + `terminal_size` | Zero-redundancy zone: do not hand-roll ioctls |
| Compile-fail macro fixtures | `trybuild` | Already committed as TASK-36 AC#3 |
| Binary-level tests | `assert_cmd` | For the `narthex-tools` `[[bin]]`; clifacet-proven |
| Grammar property tests | `proptest` | Pairs with doc-18: round-trip, `--` isolation and provenance preservation are properties, not example lists |

Already in the workspace, no action: `serde`, `serde_json` (+`preserve_order`),
`indexmap`, `thiserror`.

## 3. Study, do not adopt

| Area | Candidate | Verdict |
| --- | --- | --- |
| argv tokenizer (doc-18) | [`lexopt`](https://github.com/blyxxyz/lexopt) — one file, no dependencies, no macros, fuzzed, imperative, pedantic `OsString`s | **Reference, possibly a vendored token layer — not the parser.** Its own README: no help generation, error messages lack context — exactly the layers narthex must own, because the goldens demand narthex's exact wording. The reference implementation already exists (`runtime/argv/`, TASK-31); lexopt's conventions list is a checklist for doc-18. **Not `clap`**: it needs the whole tree at parse time (doc-12) and contradicts an IR-derived parser |
| Table renderer | `tabled`, `comfy-table` | **Do not adopt while parity is the goal.** Python tables are Rich (`output/rich.py`, `output/blocks.py`); another crate produces different bytes. Rich-layout renderers stay Python crossing `call` (doc-31 §2) until a port proves parity; TSV/plain/help port directly |
| Shell completions | `clap_complete` (clifacet) and kin | **No crate.** `clap_complete` requires clap; no mature IR-agnostic generator exists, and the IR *is* the command tree. Scripts are templates over IR data (the same shape as the TASK-42 manifest); `minijinja` only if templates outgrow `format!` |
| JSON Schema | `schemars` | **Skip for now.** schemars derives from Rust *types*; narthex projects schema from IR *instances*, and IR→JSON already exists via serde. Revisit only for validating IR against a meta-schema |

## 4. Build — a crate here *would be* the redundancy

| Area | Why not a crate |
| --- | --- |
| DI graph | Off-the-shelf DI assumes Rust-native constructors and type maps. narthex's graph is lazy-by-contract, scoped, cleanup-ordered identically to Python, with bodies crossing `provide` (TASK-34). Two DI models is the redundancy being avoided |
| Config precedence and provenance | Must match Python's file → env → flags order exactly; small, parity-critical, and the `Origin` model is narthex's (doc-23) |
| Policy, middleware, failure taxonomy | decision-7 and TASK-34 are the specification; these are the framework's IP |

## 5. Defer or deliberately absent

- **TUI and prompts** (`ratatui`, `inquire`): decision-16 keeps them
  Python-side; clifacet remains prior art (doc-12).
- **`insta`**: the repository already has a golden system; a second snapshot
  mechanism would duplicate the machinery that arbitrates the first.
- **`tracing`** (+ OpenTelemetry bridge): adopt with decision-19 / doc-9 work,
  not before.
- **`zeroize`** for `Secret`: optional memory hygiene; no parity effect.

## 6. How a crate enters

```text
cargo add → Cargo.lock → deny.toml (license/source) → security.yml sweep
          → WHY comment in Cargo.toml → Renovate cargo group
          → feature-gate if not universal → goldens still byte-exact
```

The shortlist for the first implementation PRs: `toml_edit`, `terminal_size`,
`pyo3-async-runtimes` + `tokio(rt)`, `rmcp` behind `mcp`, `trybuild`,
`assert_cmd`, `proptest`, `syn` + `quote` + `proc-macro2` for task-36's
macros (already in the lock through `serde_derive`) — plus `lexopt` read while
porting `runtime/argv/`, not depended on.

## 7. Sources

doc-12 (clifacet review: prior art, feature-boundary lesson), doc-13 (bindings
checked 2026-12-03), clifacet's `Cargo.toml` pins (`rmcp 3.11.0`,
`toml_edit 0.25.17`, `minijinja 3.1.0`, `trybuild`, `proptest`, `assert_cmd`),
decision-16, decision-19, decision-28, TASK-31, TASK-36, TASK-39, TASK-42.
