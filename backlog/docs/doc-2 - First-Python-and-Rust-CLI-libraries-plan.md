---
id: doc-2
title: 'First Python and Rust CLI libraries: plan'
type: guide
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T23:07:01Z'
---

# First Python and Rust CLI libraries: plan

Solo plan for v0.1 of a Python library and a Rust library that build command-line tools, and nothing else. No TUI, HTTP, workers, build profiles, events or toolchain in v0.1. The IR and a conformance suite with goldens are the contract between the two libraries.

The repository is the monorepo `Archont561/narthex`.

## Milestones

| Milestone | Target | What you have |
| --- | --- | --- |
| M0 Specs and harness | weeks 1–2 | IR v0, six specs, scenario and stage runners, ten scenarios |
| M1 Python walking skeleton | weeks 3–4 | one command end to end, first goldens |
| M2 Python v0.1 usable | weeks 8–10 | usable pure-Python library, published |
| M3 Rust v0.1 | weeks 19–22 | two libraries, parity green, crates published |
| M4 One core | weeks 26–30 | Python engine replaced by the Rust core, wheel, fast path |

## What v0.1 contains

| In | Later |
| --- | --- |
| app and command tree, explicit registration | file-system routing, plugins |
| typed options and arguments: defaults, choices, constraints, `Secret`, env binding | config files, profiles |
| argv grammar: `--opt=v`, `-n5`, `-abc`, `--`, `--no-flag`, repeatable options | completions, man pages |
| validation in the engine from the IR type system | Pydantic, except inside custom codecs |
| help at every level; usage errors with a suggestion | |
| commands return data; `table`, `json`, `plain`; stdout is data, stderr is diagnostics; no colour when piped | custom renderers |
| failure taxonomy mapped to exit codes | HTTP status mapping |
| `ctx`: env, cwd, terminal, logger, cancel, prompt and confirm on a TTY, refusal when piped | |
| DI: providers, request scope, LIFO cleanup, lazy by contract | group and app scopes, loaders |
| middleware chain | |
| async handlers; SIGINT cancels and exits 130 | |
| `myapp manifest` prints the IR | launcher fast path |

## How the two libraries relate

- **One IR** (JSON Schema, versioned) and **one conformance suite** with goldens.
- **Python is the design lab and the reference.** Pure Python, quick to change, and it produces the goldens.
- **Rust is the core.** `narthex-core` holds the pipeline, `narthex-macros` the attributes, `narthex` the facade. It is written against the frozen IR v0 and must reproduce the goldens byte for byte.
- **Then the Python engine is swapped for the Rust core** through PyO3, and the pure-Python engine stays as the differential oracle.

Starting with PyO3 would put wheels, the async bridge and proc-macro friction on the critical path before the IR shape is known. The price is a Python engine of about 3,000 lines that is written to be replaced.

## Repository layout

```text
narthex/
├── spec/             # ir.schema.json, grammar, help, errors, renderers, di, scenarios
├── conformance/      # scenarios, fixtures, goldens
├── python/           # pure-Python reference
├── rust/
│   ├── narthex-core/     # IR, parser, policy, DI, renderers, help
│   ├── narthex-macros/   # #[app], #[commands], #[command], #[option]
│   └── narthex/          # facade and run()
├── examples/
└── adr/
```

## The API both expose

Python:

```python
app = App("myapp", version="1.0.0")

@app.command("users list", renderer="table", columns=["id", "name", "email"])
async def users_list(
    ctx: Context,
    service: UserService = Depends(),
    active: bool = True,
    limit: Annotated[int, Option(short="n", ge=1, le=100)] = 20,
) -> list[User]:
    """List users."""
    return await service.list(active=active, limit=limit)
```

Rust:

```rust
#[narthex::app(name = "myapp", version = "1.0.0")]
struct MyApp;

#[narthex::commands]
impl MyApp {
    /// List users.
    #[command(renderer = "table", columns = ["id", "name", "email"])]
    async fn users_list(
        &self,
        cx: &Cx,
        svc: &UserService,
        #[option(long, short = 'n', default = 20, ge = 1, le = 100)] limit: u32,
        #[option(long, default = true)] active: bool,
    ) -> Result<Vec<User>, Failure> {
        svc.list(active, limit).await.map_err(Failure::from)
    }
}

fn main() -> ExitCode { narthex::run(MyApp) }
```

Build the Rust builder API first and put the macros on top: the macros expand to the builder, and the harness defines its reference apps with the builder.

## Specs to fix before the second implementation

- **IR v0**: stable `command.id` and `param.id`; types `str`, `int`, `float`, `bool`, `datetime`, `duration`, `path`, `enum`, `list[T]`, `optional[T]`, `model`, `custom`; constraints `min`, `max`, `min_length`, `max_length`, `pattern`, `choices`.
- **Argv grammar**: long and short forms, bundling, `=`, `--`, negation, repetition, arity, precedence argv > env > default.
- **Help layout**: section order, option line format, wrapping at 80 columns for goldens.
- **Errors**: the closed failure kinds and their exit codes; message templates.
- **Renderers**: the table layout algorithm, the JSON shape, `plain`, stream discipline.
- **DI semantics**: laziness, scope, cleanup order.
- **Scenario format**: argv, stdin, env, TTY width, expected exit, stdout, stderr, manifest. Stage fixtures cover tokenize, bind, validate, help and table.

About 80 scenarios cover grammar, validation, help, errors and exit codes, renderers, stream discipline, laziness, cleanup order, env binding, secrets, signals, manifest equality and determinism.

## What proves each milestone

- **M1**: one declaration gives `myapp users list --limit 5`, a help golden, a usage error with a suggestion, and JSON when piped.
- **M2**: `--help` constructs no provider, cleanup runs in reverse order, SIGINT cancels, and the secret canary appears in no output or manifest.
- **M3**: the Rust binary matches Python byte for byte on stdout, stderr and exit code for every scenario, and emits the same manifest.
- **M4**: `--help` answers from the embedded manifest within the startup budget, and the Python API is unchanged.

## Parity traps

| Trap | Python default | Rust default | Rule |
| --- | --- | --- | --- |
| Float formatting | `repr` | `{}` | shortest round-trip, exponent form when the decimal exponent is below −4 or 16 and above |
| Display width | `unicodedata` | `unicode-width` | one shared fixture of 300 strings; ambiguous width counts as 1 |
| JSON key order | insertion order | sorted keys unless `preserve_order` | enable `preserve_order`; order is model field order |
| Wrapping | `textwrap` | custom | greedy on spaces, hard-break long words |
| Datetime parsing | `fromisoformat` | `chrono` | RFC 3339 only; `Z` for UTC |
| Error wording | — | — | templates in `spec/errors.md` |

## Risks

| Risk | Mitigation |
| --- | --- |
| Context switching between Python and Rust | Do not interleave: finish Python v0.1, then work on Rust full time |
| IR churn after the freeze | Freeze only the CLI subset; add fields additively; version the IR |
| Goldens capture Python quirks | Write scenarios from the spec; review every golden once; changes need a written decision |
| Parity traps (table above) | Pin each in the spec; shared fixtures; canonical formatters |
| The Python engine outgrows its throwaway role | Timebox it to the v0.1 table: no HTTP, TUI, loaders or performance work |
| Proc-macro complexity | Builder API first, macros second, compile-fail fixtures |
| Windows behaviour (signals, colour) | Decide in week 1 whether v0.1 supports it; goldens assume POSIX |
| No feedback before the Rust investment | Publish at M2 and get users first |

## Stopping points

- **M2**: a usable pure-Python library. If the Rust investment does not yet make sense, stop here.
- **M3**: two libraries with the same behaviour, proven by the suite.
- **M4**: one core, with the fast path and the wheel.

## Sources

- doc-12 — clifacet review and feature proposals
- doc-13 — One Rust runtime, three authoring experiences
- doc-14 — Python authoring, with an HTTP surface
- doc-16 — Development plan: prototype first, then port
