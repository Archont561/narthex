---
id: doc-31
title: 'Deduplication: moving the logic to the Rust core'
type: specification
created_date: '2026-12-20T00:00:00Z'
updated_date: '2026-12-20T00:00:00Z'
---

# Deduplication: moving the logic to the Rust core

0.2 makes the release line Rust-based through PyO3 (decision-28). This note is
the deduplication contract for that move: how logic travels from the Python
engine into `narthex-core` **without two implementations living side by side**,
and what Python gains from the trip.

## 1. The rule

**One behavior, one implementation.** The seam decides where each piece lives —
portable logic (grammar, ordering, derivation) to Rust, Python-shaped logic
(typing semantics, I/O, widget drawing) to Python — and the only crossings are
the IR and the Host SPI. Duplication is not avoided by care; it is avoided by
making the **completion criterion deletion**: when a stage's port is proven,
the Python counterpart is removed (TASK-71). The goldens are byte-exact
(TASK-29), and the differential runs (TASK-37, TASK-40) are the detector for
anything that drifted while both engines briefly coexisted.

## 2. What moves, what stays

Paths are the current tree under `packages/narthex/src/narthex/`.

| Logic today | Owner after the move | Why |
| --- | --- | --- |
| `runtime/argv/` — parsing, selection, vocabulary (~747 lines) | **Rust** — tokenizer and binder (TASK-31) | Pure grammar; decision-27 measured it as portable, and doc-18 is its specification |
| `runtime/engine.py` — the invocation pipeline | **Rust** — core-owned with a pluggable executor (TASK-34) | Lifecycle, lazy-by-contract, dry-run and cancellation guarantees must be enforced once (doc-13 §2.3) |
| `runtime/depends.py` — the DI graph | **Rust** graph (structure, caching, cleanup order); **bodies** cross `provide` | One graph implementation; Python only constructs values |
| `output/help.py`, `output/tsv.py`, `output/plain.py` | **Rust** (TASK-32, TASK-33) | Derived from the same IR the parser uses; cannot drift from it |
| `output/rich.py`, `output/blocks.py` — Rich layouts | **Rust** for the built-in table and tree (`render/rich.rs`, TASK-74); **Python renderer** crossing `call` for the rest, until a port proves byte parity | Python tables are Rich; a Rust table crate would produce *different bytes*, so the layout is drawn from Rich's own rules. The goldens decide, not the crate |
| `core/rules.py`, validation, error taxonomy and exit codes (decision-7) | **Rust** | Validation lives where the grammar lives; `Failure` kinds carry the codes |
| Built-in type conversion (token → `int`, `bool`, …) | **Rust** | One implementation for the types every language shares |
| `core/reflect.py` and the declaration reflectors (`get_type_hints`, `inspect.signature`, `get_origin` — decision-27's eight files) | **Stays Python** — it *produces* the IR | Rust never reimplements CPython's typing semantics (decision-28) |
| Custom-type codecs (`schema`, `decode`, `encode`) | Registered on the host, called through the SPI | The IR references types by name plus codec, never by host type system |
| `runtime/host.py`, `runtime/interaction.py` | Becomes the **Python Host** — `call`, `provide`, `ask` | Bodies, prompts and terminal drawing are Python's |
| `settings/`, `shell/`, `templating/`, `agents/`, importlib/subprocess/ast | **Stay Python**, split per section 4 | I/O and Python-shaped work |

## 3. What `narthex-py` does (TASK-39)

1. **Expose `run(ir, argv, host)` as the single entry.** Python builds the IR
   by reflection, then hands the whole invocation over: Rust tokenizes argv,
   validates against the IR, runs policy → DI → loaders → handler → render →
   exit, touching Python only through the Host trait:

   ```rust
   fn call(&self, handler: HandlerId, input: Value, cx: &Cx) -> …   // handler bodies
   fn provide(&self, provider: ProviderId, cx: &Cx)          -> …   // DI bodies
   fn ask(&self, question: Question, cx: &Cx)                -> …   // prompts, forms
   ```

   Each crossing holds the GIL for the duration of the Python call
   (TASK-34 AC#1).

2. **Wrap the existing registry; rewrite nothing.** Handlers, providers and
   prompts stay Python exactly as written — the Host adapts them. This is why
   the move is a port of the *engine*, not a rewrite of the applications.

3. **Map exceptions to `Failure` with the same kind and message**
   (TASK-39 AC#4). The taxonomy has one definition; a Python exception is
   translated at the boundary, never reinterpreted. Streaming (doc-22) and
   cancellation travel the same way — the discipline lives in the SPI so it is
   not implemented twice.

4. **Bridge async without blocking** (TASK-39 AC#2): Tokio drives the pipeline,
   Python futures are scheduled onto asyncio, and every future is drained
   before the process exits (AC#3).

5. **Flip every entry through it** — `App.run()`, `narthex.testing.run`, the
   console script — so there is no test path and no real path, only one. The
   doc-28 lesson stands: a gate that tested a different package than the
   repository looked green; the engine flag (TASK-40) must prove *which* engine
   actually ran.

## 4. The services seam

Settings, shell, templating and agents are the four provided dependencies
(`get_settings`, `get_shell`, `get_agent`, `get_host` — doc-20). They do not
change shape; each splits along the seam:

| Service | Portable half → Rust | Python-shaped half → stays Python | Crossing |
| --- | --- | --- | --- |
| Settings | Config stage: source precedence (file → env → flags), merge order, `Origin` provenance (doc-23), TOML file reading | Typed model: `Field`, `Secret[str]`, construction and validation | `provide(get_settings)`; secrets never enter the IR or a record (doc-24) |
| Shell | Completion generation from the IR, `ShellKind`, width/tty/pipe detection, the TSV renderer (TASK-43) | Prompt rendering and any TUI drawing (`interaction.py`) | `ask(question, cx)` — Rust decides *that* a prompt is needed; Python draws it |
| Templating | The render stage and the named-renderer registry; default renderers are core code | Jinja2 rendering itself (`templates=`, `help_template`) | A custom template is a renderer invoked like a handler — `call` |
| Agents | MCP tool derivation from the IR, manifest/OpenCLI export (decision-22, TASK-49), later the stdio loop | `get_agent` helpers handlers use | `provide(get_agent)`; exposure itself needs no crossing |
| `get_host` | It *is* the `Cx`: streams, terminal, width, capabilities — one Rust struct | Python's view of it through the binding | passed into every crossing |

Handler code does not change: `Depends(get_settings)` resolves the same name in
both languages; only where the graph node's implementation lives differs, and
that is decided once per service by the typing-semantics rule.

## 5. Migration order

1. Freeze the IR (doc-19, TASK-30–33) and the goldens (TASK-29) — already the
   contract.
2. Port `runtime/argv/` first: self-contained, testable against goldens alone
   (TASK-31).
3. Host trait and pipeline in core (TASK-34); Python Host and
   `run(ir, argv, host)` (TASK-39) — end-to-end for the reference suite.
4. Builder and macros for Rust authors (TASK-35, TASK-36).
5. Flip the entries behind `NARTHEX_ENGINE=rust|python` — the flag is
   temporary (TASK-40).
6. Differential runs: every scenario executes **both** engines and byte-compares
   (TASK-37).
7. **Delete** the Python counterpart of each proven stage (TASK-71) — argv
   parsing, the engine loop, the DI graph, help and the simple renderers.
8. Parity window green → remove the flag and the fallback. Two engines never
   become "the way it is".

### 5.1 The detector (TASK-37)

Step 6 is a tool, not a habit: `narthex_repo.parity` runs every case of the
reference suite through Python's `engine.drive` *now* — not through the copy
the fixtures recorded — and through the Rust facade's `run_with`, then diffs
the exit code, the records, both streams, the trace of what crossed and the
document the declarations assemble. The Rust side is
`examples/conformance/src/bin/parity.rs`, built from the same app declarations the
task-35 suite replays, so the comparison is between two implementations and
never between two transcriptions of one.

Two properties make it evidence rather than a smoke test:

- **The report is deterministic.** One digest per channel per case, no
  timestamps, no durations, no absolute paths, so `crossgrain run
  parity-check` answers with the same bytes everywhere, and a change in the
  bytes is a change in behavior.
- **What is not compared is declared.** `conformance/known-differences.json`
  carries one entry per normalization, each with its reason; an entry no case
  needed fails the leg. A difference that stopped existing is recorded as
  gone, not kept as folklore.

The suite it runs today is the pipeline suite — the scenarios both
implementations implement. Everything the Python engine still owns alone (the
Rich layouts, prompt drawing, the services) is out of scope until its port
lands, which is why the deletions of step 7 wait on this leg staying green
rather than on this note.

## 6. What the move buys Python

- **Speed where Python is slow for the wrong reasons.** Tokenizing, validation,
  help layout and the render loop are per-invocation CPU work in pure Python
  today; they become native. The launcher (TASK-42) answers `--help`,
  `--version`, completions and usage errors from an embedded manifest in a
  couple of milliseconds *without booting the interpreter at all*.
- **One engine, no drift.** Every fix lands once and serves both languages —
  the deduplication dividend, not just the removal of duplicated code.
- **Honest numbers.** Speed claims are measured by the differential harness and
  the launcher budget (TASK-40, TASK-42), never assumed; a regression in either
  engine fails the suite.

## 7. The forward guard

Every new feature asks one question: **does it need Python's typing
semantics?** Yes → Python-side, or it crosses the Host SPI. No → Rust, with no
shadow copy left behind. That rule, plus TASK-71's deletion criterion, is what
keeps the split from re-growing two engines. Line counts make it visible:
`runtime/argv/`, `engine.py` and `depends.py` trend toward adapters, and
`core/` shrinks toward the reflector and codecs.

## 8. Sources

decision-28 (direction and seam), doc-13 (core-owned pipeline, Host sketch),
doc-19 (the IR), doc-23 (provenance), doc-24 (secrets), doc-28 (the gate that
tested the wrong package), decision-7 (failure taxonomy), TASK-29, TASK-30
through TASK-34, TASK-37, TASK-39, TASK-40, TASK-42, TASK-71.
