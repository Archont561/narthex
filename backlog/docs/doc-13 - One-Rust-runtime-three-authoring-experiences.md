---
id: doc-13
title: One Rust runtime, three authoring experiences
type: specification
created_date: '2026-12-03T23:04:30Z'
updated_date: '2026-12-03T23:19:17Z'
---

# One Rust runtime, three authoring experiences

> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

Design note for a Rust core with a proc-macro API, a PyO3 binding for Python and a napi-rs binding for TypeScript.
Checked against PyO3 0.29, pyo3-async-runtimes 0.2x, napi-rs v3, maturin and Bun/Node docs on 3 Dec 2026.

---

## 1. Verdict

**Yes, it is buildable, and every piece exists today.** The bindings are not the hard part. Three decisions determine whether it works:

1. **A language-neutral schema IR.** All three languages emit the same description of commands, parameters, types, defaults, injections, loaders and renderers. The core derives the parser, help, completions, JSON Schema, MCP tools, forms and docs from it. Nothing else gives you "similar API shape" — the shape is the IR.
2. **The core owns the pipeline; the host owns the bodies.** Parse → policy → config → DI → loaders → handler → render → exit lives in Rust. Python/TypeScript/Rust supply handler and provider bodies through one `Host` trait.
3. **A build-time manifest so cheap invocations never boot the host.** If handlers are written in Python or TypeScript, the process must start Python or Node to run them. The real win is that `--help`, `--version`, completions, `schema`, usage errors and unknown commands are answered by a native launcher in a couple of milliseconds without importing anything.

What is genuinely hard: TypeScript erases types (you need a compile-time transformer), two event loops share one process (Tokio plus asyncio or libuv), and distribution gets heavier.

---

## 2. Architecture

```text
                    ┌────────────────────────────────────────────┐
                    │                 core (Rust)                │
                    │  schema IR · parser · policy · config      │
                    │  DI graph · loaders · renderers · plans    │
                    │  help · completions · JSON Schema · MCP    │
                    └──────────┬─────────────────────┬───────────┘
                               │ Host trait (async)  │
            ┌──────────────────┴───┐   ┌─────────────┴──────────────┐
            │ macros (proc-macro)  │   │ bindings                   │
            │ Rust authors         │   │ PyO3  → Python authors     │
            │                      │   │ napi-rs → TS authors       │
            └──────────────────────┘   └────────────────────────────┘
                               ▲
                               │ manifest (IR) emitted at build time
                    ┌──────────┴───────────┐
                    │ launcher (native)    │  fast path: help, version,
                    │ reads the manifest   │  completions, schema, usage errors
                    └──────────────────────┘
```

### 2.1 Contract one: the schema IR (data)

```json
{
  "ir": 1,
  "path": ["users", "list"],
  "summary": "List users.",
  "effects": "read",
  "renderer": "table",
  "params": [
    { "name": "active",  "kind": "option", "type": { "t": "bool" }, "default": true },
    { "name": "limit",   "kind": "option", "type": { "t": "int", "min": 1, "max": 100 }, "default": 20 },
    { "name": "service", "kind": "inject", "key": "myapp.services.users.UserService", "scope": "group" }
  ],
  "loaders": [], "middleware": ["audit"], "secret_params": [], "deprecated": null
}
```

Versioned, JSON-serialisable, produced by each authoring layer and consumed only by the core. Custom types are referenced by name plus a registered codec (`schema`, `decode`, `encode`), so the IR never depends on a host type system.

### 2.2 Contract two: the host SPI (code)

```rust
pub trait Host: Send + Sync + 'static {
    fn call(&self, handler: HandlerId, input: Value, cx: &Cx)
        -> impl Future<Output = Result<Value, Failure>> + Send;
    fn provide(&self, provider: ProviderId, cx: &Cx)
        -> impl Future<Output = Result<Provided, Failure>> + Send;   // value + optional async disposer
    fn ask(&self, question: Question, cx: &Cx)
        -> impl Future<Output = Result<Answer, Failure>> + Send;     // prompts, forms, dynamic choices
}
```

Everything else — lazy-by-contract dependencies, inert dry runs, stream discipline, cancellation, exit codes, parity — is implemented once, in Rust, and cannot drift between languages.

### 2.3 Who owns the pipeline?

| | Core-owned (recommended) | Host-owned |
| --- | --- | --- |
| Lifecycle | one implementation | three, one per language |
| Lazy / dry-run / cancel guarantees | enforced centrally | each binding must remember |
| Async bridging | needed (Tokio ↔ asyncio / libuv) | none for the pipeline |
| Stack traces | split across the boundary | native |
| Drift risk | low | high |

Recommendation: core-owned pipeline with a pluggable `Executor`, plus a thin host-driven entry (`await core.run(app, argv)`) for tests and embedding.

---

## 3. The same command in three languages

The shape is identical in structure: **context first, injected dependencies next, user parameters last, metadata as attributes, return data instead of printing.**

### Rust

```rust
#[app(name = "myapp", commands)]
struct MyApp;

#[commands]
impl MyApp {
    /// List users.
    #[command(effects = "read", renderer = "table")]
    async fn users_list(
        &self,
        cx: &Cx,
        svc: &UserService,
        #[option(long, default = 20, ge = 1, le = 100)] limit: u32,
        #[option(long, default = true)] active: bool,
    ) -> Result<Users, Failure> {
        svc.list(active, limit).await.map_err(Failure::from)
    }
}
```

### Python

```python
@command(effects="read", renderer="table")
async def list(
    ctx: Context,
    service: UserService = Depends(),
    active: Annotated[bool, Option()] = True,
    limit: Annotated[int, Option(ge=1, le=100)] = 20,
) -> Users:
    """List users."""
    return await service.list(active=active, limit=limit)
```

### TypeScript

```ts
/** List users. */
export const list = command(
  { effects: "read", renderer: "table" },
  async (
    ctx: Context,
    service: UserService = depends(UserService),
    active: boolean = true,
    limit: number = 20,
  ): Promise<Users> => service.list({ active, limit }),
);
```

The one unavoidable spelling difference: Rust has no default arguments, so defaults are attributes and optionality is `Option<T>`. Python and TypeScript carry defaults and `Depends()` / `depends()` in the signature itself — those are **values**, evaluated at call time, so the runtime can see them without any decorator machinery. Only *types* need a static extractor.

---

## 4. How each language produces the IR

| | Extractor | What it reads | Caveat |
| --- | --- | --- | --- |
| Rust | proc macro (`syn` + `darling`) | `syn::Type`, `#[option(..)]` attributes, doc comments | custom types need a derive for a `Schema` trait; generics need bounding |
| Python | `inspect.signature` + `typing.get_type_hints` | annotations, `Annotated` metadata, defaults, `Depends()` markers | forward references need the module globals; ~0.1–1 ms per command at import |
| TypeScript | compile-time transformer | the type annotations and default expressions in the AST | types are erased at runtime — this is a build step |

### TypeScript is the crux

`emitDecoratorMetadata` with legacy decorators only gives you class constructor types; it loses unions, literals, aliases and interfaces. Stage-3 decorators do not expose parameter types at all. So there are three viable routes:

1. **Transformer (recommended).** A `ts-patch` / `ttsc` transformer, or an SWC / esbuild plugin, reads each exported command's signature and emits `__register("users list", { params: [...] }, list)`. `typia` proves the approach at scale: it generates JSON Schema, validators and LLM tool schemas from plain types at compile time. Zero runtime reflection, full fidelity.
2. **Builder fallback.** For no-build runtimes (`tsx`, `bun run`, Deno): `command({ params: { limit: option(int({ max: 100 }), 20) } }, handler)` or Zod/TypeBox schemas as the source of truth. A second API shape, but always available.
3. **Runtime defaults only.** Defaults and `depends()` are visible at runtime; types are not. Enough for DI, not for parsing.

The transformer should also emit the manifest, which makes TypeScript the easiest of the three for the fast path.

### Python: do not delegate validation to Pydantic

Pydantic's `TypeAdapter` could produce schemas, but then Python commands would validate differently from Rust and TypeScript ones. Map Python annotations straight onto the IR and let the core validate, so all three share one set of semantics. Use Pydantic only inside custom-type codecs.

---

## 5. The bridges

### 5.1 Python — PyO3 0.29

- **API:** `Python::attach` / `Python::detach` (renamed from `with_gil` / `allow_threads` in 0.26). MSRV 1.83. Since 0.28 a module is usable on free-threaded builds unless it declares `#[pymodule(gil_used = true)]`. 0.29 adds the `abi3t` stable ABI (PEP 803), so one wheel can target GIL and free-threaded 3.15+.
- **Async:** Rust on Tokio, Python coroutines on the asyncio loop. `pyo3_async_runtimes::tokio::into_future` turns a Python awaitable into a Rust future; `future_into_py` does the reverse. Async generators (streaming loaders) sit behind the `unstable-streams` feature, or you drive `__anext__` yourself.
- **Rule that avoids deadlocks:** host→core calls must be synchronous-and-fast or return Python awaitables; core→host calls are awaited through `into_future`. Never block the Python thread on a Tokio worker that is itself waiting for the GIL.
- **GIL:** every Python call needs `Python::attach`, so Tokio workers serialise on the GIL. Fine for coarse-grained command handlers; free-threaded builds remove the bottleneck if your dependencies are thread-safe.
- **Shutdown hazard:** a future's result is delivered to asyncio on a Tokio worker, so a process can start finalizing while that worker is still inside Python; on Linux that ends the worker mid-unwind and aborts what had already answered, with `PyGILState_Release: thread state ... must be current when releasing` (task-93). The binding therefore owns its runtime and shuts it down from `atexit`, with the GIL released, so its workers are joined before finalization begins. "Drain every future, then exit without finalising" is the other way out, and it is not available to an embedder that does not own `main`.
- **Signals:** Rust installs SIGINT/SIGTERM and trips the cancel token; Python sees a cancellation exception that maps to `Failure::cancelled`.
- **Packaging:** maturin builds an `abi3`/`abi3t` wheel with a console script; `bindings = "bin"` ships a Rust launcher as a wheel script. Embedding Python needs `auto-initialize`, which links libpython — that breaks fully static/musl builds and needs a matching libpython at runtime. For a self-contained artifact, ship a directory (or self-extracting archive) with a relocatable CPython; do not promise a single static binary.

### 5.2 TypeScript — napi-rs v3

- **API:** `Function` replaces the deprecated `JsFunction`; `ThreadsafeFunction` was redesigned around ownership and is shareable via `Arc`. `#[napi] async fn` runs on napi-rs's Tokio runtime and returns a `Promise`; `AsyncTask<T>` runs on libuv's pool. Only the JavaScript thread may touch `Env` or raw handles.
- **Calling JS from the pipeline:** hand a `Function`/`ThreadsafeFunction` owned Rust data; JS runs the handler on the event loop; a `.then` registered through a threadsafe function completes a oneshot channel the Rust side awaits.
- **Cancellation:** dropping a JS `Promise` does not cancel the Rust future, so you need an explicit protocol (`ctx.signal: AbortSignal` ↔ core `Cancel`).
- **Runtimes:** Node is primary. Bun is best-effort in upstream napi-rs CI (non-blocking). Deno is not in the napi-rs matrix. Electron works. A WASI fallback exists, and threaded WASI targets are supported.
- **Packaging:** `napi build --platform` produces the `.node` file plus a loader that tries the local file, then the optional platform package, then WASI. There is **no** napi-rs "standalone binary" mode. For a single file, use Bun's `--compile` (it embeds `.node` addons), Node's single-executable application (bundle the addon as an asset, write it to a temp file, `process.dlopen`), or embed a JS engine in Rust (`deno_core`, `rquickjs`, `boa`) instead of napi-rs.

### 5.3 Rust

Direct. An `Executor` trait (as in clifacet's decision-26) keeps the core runtime-agnostic; Tokio is the default.

---

## 6. What crosses the boundary

| Concern | Approach |
| --- | --- |
| Values | A JSON-compatible `Value` with tagged extensions (bytes, path, uuid, datetime, decimal, secret). PyO3 and napi-rs (`serde-json`) both convert. Custom types use registered codecs. |
| Context | One Rust `Cx`; each binding exposes it as a native class with the same methods (`print`, `fail`, `confirm`, `resolve`, `progress`, `signal`). |
| DI | The IR describes the graph (key, scope, lifetime, provider handle). Rust resolves order, caches, scopes and LIFO cleanup; providers are host callbacks. Python async-generator providers are entered and exited through `into_future`. |
| Loaders | IR nodes with cache, retry, timeout and parallel-safety metadata; Rust schedules and deduplicates them; bodies live in the host. |
| Renderers | Built-ins in Rust, so output is byte-identical whichever language wrote the command. Custom renderers are host callbacks. |
| Secrets | Marked in the IR; the core redacts in help, provenance, logs, plans and telemetry; hosts wrap values in a `Secret` type. |
| Errors | Host exceptions map to `Failure { kind, message, code }`; the host traceback is kept for `--debug`. |
| Streaming | Host yields items; the core renders incrementally (`jsonl`). The roughest edge: driving Python async generators and JS async iterables from Rust. A host-driven `Sink` is the safer fallback. |

**Cross-language parity** falls out for free: the same scenario can be run against Rust, Python and TypeScript implementations of a command, with identical stdout, stderr discipline and exit codes asserted by one harness.

---

## 7. The fast path and the manifest

```text
myapp --help                 → launcher + manifest           ~2 ms     (no Python, no Node)
myapp completion zsh         → launcher + manifest           ~2 ms
myapp schema                 → launcher + manifest           ~2 ms
myapp users list --limit 5   → boot host → import handlers   15–200 ms
```

The manifest is the IR for the whole tree, emitted at build time:

- Rust: generated by the macros (or a `build.rs`-free codegen step).
- TypeScript: emitted by the transformer.
- Python: `myapp manifest` imports the app once and dumps the IR (cached by content hash).

The launcher embeds it (`include_bytes!`) or reads it from disk. In development it can be regenerated on demand. `myapp manifest --check` fails CI on drift, exactly like clifacet's `write-skill --check`.

Anything that needs live host data — dynamic completions, prompts with remote choices, custom validators — is not on the fast path and boots the host normally.

Rough budget (order of magnitude, not measured):

| Phase | Rust | Python | Node |
| --- | --- | --- | --- |
| Launcher start | 1–2 ms | 1–2 ms | 1–2 ms |
| Host boot | — | 15–25 ms | 30–40 ms |
| Import handlers | — | 20–200 ms | 20–150 ms |
| Core: parse, policy, config, help | < 1 ms | < 1 ms | < 1 ms |

---

## 8. Risks and limits

1. **You do not escape host startup for real work.** The Rust core removes framework overhead and gives you the fast path; it does not make a Python command start in 2 ms.
2. **Two event loops in one process.** Tokio plus asyncio or libuv. Reentrancy, shutdown ordering and "who owns the main thread" are where the bugs will be.
3. **TypeScript needs a build step** for the signature-first experience. The builder fallback is a second shape to maintain.
4. **Debuggability drops** across the boundary: split stack traces, heavier build pipelines, a Rust toolchain for Python and TS authors unless you ship prebuilt wheels and platform packages.
5. **"Similar" is structural, not literal.** Rust has no default arguments; standard TS decorators have no parameter decorators; Python has `**kwargs`. Keep the vocabulary identical (`command`, `Context`, `Depends`, `Option`, `loader`, `renderer`, `middleware`, `effects`) and accept different spelling.
6. **A single static binary with embedded CPython is not realistic today** because of libpython linkage. Bun `--compile` or Node SEA can produce single-file TS artifacts; Python ships as a wheel or a bundled directory.
7. **Maintenance surface:** core, macros, two bindings, a transformer, a manifest format and packaging for roughly ten platforms. Sequence it.

---

## 9. Suggested sequencing

1. **Core + Rust macros + one real application.** Prove the IR and the pipeline before any binding exists.
2. **Manifest + native launcher.** This is the feature that justifies Rust for host-language authors; build it before the bridges.
3. **Python binding.** Reflection is easy, so it proves the host-callback model and the asyncio bridge at the lowest risk.
4. **TypeScript transformer + napi binding.** The riskiest piece goes last, with the builder fallback as a safety net.
5. **MCP and HTTP frontends.** They are just more frontends over the same core.

---

## 10. Naming

> Settled on 2026-12-03: the project is named `narthex` (doc-11, decision-4). The search below is kept as it was written.

`forge` is taken on crates.io, PyPI and npm (and collides with Atlassian Forge, Laravel Forge and Foundry's `forge`). The names below were checked against the three registries on 3 Dec 2026 by exact name only — no trademark, domain or GitHub-org checks.

### Free on all three

| Name | Meaning | Fit | Watch out for |
| --- | --- | --- | --- |
| **`triune`** | threefold in unity | one runtime, three authoring experiences — literally the concept | encodes "three", so a fourth binding ages the name; also a theological term |
| **`trunnion`** | the cylindrical pivot that mounts a cannon or telescope | the core is the pivot; each language is a mount | obscure; spelling |
| **`turnbuckle`** | joins and tensions two cables | "one turnbuckle, three cables" | long, mechanical |
| **`narthex`** | the entrance porch between outside and inside | the threshold of the CLI | church-architecture connotation |
| **`limbeck`** | a distillation vessel | condenses many sources into one | very obscure |
| **`calcine`** | to heat a substance to decompose it | — | the meaning is not flattering |

### Free on two of three

| Name | Meaning | Free on | Fit |
| --- | --- | --- | --- |
| **`trivet`** | three-legged stand that holds a pot over the fire | PyPI | best forge-adjacent metaphor: three legs, one pot |
| **`tuyere`** | the nozzle of a forge's bellows | PyPI, npm | keeps the metalwork theme |
| **`trefoil`** | a three-lobed leaf — one stem, three leaves | crates.io | three authoring experiences |
| **`cognate`** | related by descent | crates.io | the three APIs are cognates — the "similar shape" idea |
| **`peen`** | the striking face of a hammer | crates.io, npm | short, metalwork |
| **`gusset`** / **`cresset`** | a reinforcing plate / a hanging fire basket | crates.io, npm | structural |
| **`electrum`** | a natural alloy of gold and silver | crates.io | an alloy of languages |
| **`cupel`** | the cup used to assay metal | npm | validation metaphor |

### Recommendation

- **If you are confident there will be exactly three:** `triune`. It is free everywhere and says the idea out loud.
- **If more bindings are likely:** `trunnion` or `turnbuckle` (both free everywhere).
- **If you want to keep the metalwork theme:** `trivet` (namespace it: `trivet-core`, `@trivet/core`) or `tuyere`.

### Family layout for any of them

| Piece | Rust | Python | TypeScript |
| --- | --- | --- | --- |
| Core | `<name>` | — | — |
| Schema IR | `<name>-ir` | — | — |
| Macros / transformer | `<name>-macros` | — | `@<name>/transformer` |
| Binding | `<name>-py` | `<name>` (import `<name>`) | `@<name>/napi` |
| Launcher and tooling | `<name>-cli` | console script | `bin` shim |
