---
id: doc-12
title: clifacet review and feature proposals
type: other
created_date: '2026-12-03T23:04:30Z'
updated_date: '2026-12-03T23:19:17Z'
---

# clifacet review and feature proposals

> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

Reviewed: [Archont561/clifacet](https://github.com/Archont561/clifacet) at `main` (`12fd8c5`, 22 Nov 2026), release **v0.10.0**.
Docs site: <https://archont561.github.io/clifacet/> · crate: <https://crates.io/crates/clifacet> · API: <https://docs.rs/clifacet>

---

## 1. What clifacet is

A Rust library (MIT OR Apache-2.0, MSRV 1.88, edition 2024) whose thesis is **"commands as values"**: a command takes validated input and returns data or a failure, and never touches a stream or a terminal. Because of that, the *same* command is reachable from several presentation modes, and a run is testable without any of them.

```rust
#[clifacet::app(name = "greet", about = "Say hello", commands)]
struct GreetApp {}

#[clifacet::commands]
impl GreetApp {
    pub fn hello(&self, #[clifacet(long, short = 'n', default_value = "world")] name: String) -> Result<String, Failure> {
        Ok(format!("hello, {name}"))
    }
}

fn main() -> std::process::ExitCode { clifacet::run_cli::<GreetApp>() }
```

**Four modes**, chosen once per run:

| Mode | Frontend |
| --- | --- |
| noninteractive | flags in; human text or `--json` out |
| interactive | conversational questionnaire (`inquire`) for *missing* arguments only |
| TUI | full-screen form (`ratatui` + `crossterm`), submitted as argv and re-parsed so diagnostics are identical |
| MCP | JSON-RPC 2.0 stdio tool server (`mycli mcp`) |

### The parts that own one decision each

| Part | Owns |
| --- | --- |
| `Policy` / `Capabilities` / `Request` | which mode a run may use — a pure function, refusal instead of silent downgrade |
| `ExitPolicy` | what each outcome costs: `0` success, `1` execution, `2` validation/usage, `130` cancelled |
| `Plan` / `Planned` / `ActionLog` | dry-run as a value type: steps + deferred work; `--dry-run` never runs the work |
| `Failure` / `FailureKind` | typed errors: validation, execution, cancelled |
| `Secret<T>` / `Provenance` | redaction by type; where each value came from, recorded *without* the value |
| `RunCx` / `Cancel` / `ProgressSink` | cooperative cancellation, timeouts, frontend-neutral progress |
| `App` / `run_with` | the pipeline: parse → settle mode → ask → validate → run/preview → render → exit |
| `clifacet::harness` | published cross-mode parity harness |
| `settings` (Figment) | flag > env > file > default, cascading presets, profiles, line-level citations |
| `schema` / `skill` / `mcp` / `completions` | agent-facing surfaces, all feature-gated |

**Feature boundaries** (the Rust equivalent of Python extras): `interactive`, `tui`, `serde`, `schema`, `skill`, `skill-minijinja`, `mcp`, `completions`, `async`, `tokio`, `settings-toml`, `settings-figment`. The base crate is deliberately tiny.

### The decisions that matter most

All 26 are in [`backlog/decisions/`](https://github.com/Archont561/clifacet/tree/main/backlog/decisions); they are unusually well argued, with prototypes compiled and measured before accepting.

- **decision-1 / 3** — one command core, many modes. Mode resolution is `Policy::resolve(Request, Capabilities)`, a pure function over three inputs. A policy is a **ceiling** (what is permitted) plus an optional **preference** (what is used when the user asked for nothing). A forbidden or impossible request is **refused** (exit 2), never silently downgraded. "A terminal is never consent to prompt." `--yes` answers confirmations only; it never selects a mode or fills a field.
- **decision-12** — secrets are a newtype whose `Debug`/`Display` are `[redacted]`; provenance holds name, source and a secret flag and *has no field for a value*, so it cannot leak one. `--help` hides env values for secret fields.
- **decision-15 → 19 → 25** — file-system command discovery was measured, built as an opt-in (`clifacet::build`, 0.5.0), then **retired** in 0.8.0 (CLI-71) once declarative controllers made it unnecessary.
- **decision-17** — a plugin API was **rejected**. Plugins are `<cli>-<name>` binaries on `PATH` (the `git-lfs` pattern) as a documented recipe, because a plugin's argv cannot be validated and sits outside the mode contract.
- **decision-22** — Figment for layered config: system / user / local cascade, profiles, command-path → config-section mapping (`[db.migrate]`), and **line-level citations** (`bad.conf:2: serve.port: invalid value '99999'`).
- **decision-24** — declarative controllers, **lazy context** (never built for `--help`, `--version`, usage errors, or a declined question), and three hooks: `before_run`, `after_success`, `after_failure(cmd, err, cx: Option<&Cx>)`.
- **decision-25** — AI agents as first-class consumers: `--json` envelope, `mycli schema`, `write-skill --check` (fails CI on documentation drift), `mycli mcp`, dynamic completions.
- **decision-26** — native async: first Ctrl-C trips a cancel token and starts a grace period, a second Ctrl-C (or grace expiry) aborts, exit 130, `--timeout`; progress has a library-owned shape and a frontend-owned look (stderr line on a TTY, nothing when piped, gauge in TUI, NDJSON in `--json`, MCP notifications).

### Testing as a published feature

`run_with(argv, capabilities, prompter, out, err)` runs the real pipeline against buffers. `Scripted` answers prompts. `clifacet::harness` records what a command received and asserts that flags, prompts and the TUI form produced **identical data**. Property tests assert that every argv exits with a documented code without panicking, that identical argv is deterministic, and that canonical input survives a round trip.

---

## 2. narthex ↔ clifacet

| narthex (your design) | clifacet | Verdict |
| --- | --- | --- |
| File-system routing + decorators | Declarative controllers; FS discovery built then retired | Keep narthex's, add guardrails (§4.3) |
| Signature is the source of truth | Same principle, via `#[clifacet(..)]` on parameters | Aligned |
| `Depends` graph with five scopes | One lazily built app context (`FromCli`); no graph | narthex is richer; adopt the laziness *guarantee* (§3.5) |
| `@loader` (cache, parallel, retry) | none | narthex is novel; it is also the natural seam for caching/mocking (§5.2) |
| `@renderer` + auto format selection | Output is app-owned (`Render`); global `--json` envelope | Keep renderers, adopt the envelope and stream contract (§3.4) |
| Middleware at app/group/command | Three lifecycle hooks | Do both |
| Interactive prompts "degrade gracefully" | Policy ceiling/preference; **refusal** over downgrade | Adopt clifacet's (§3.1) |
| `ctx.dry_run` flag checks | `Plan` value type + `ActionLog`; `--dry-run` cannot run the work | Adopt clifacet's (§3.2) |
| Nine-layer config precedence | flag > env > file > default, cascade, profiles, line citations | Keep the nine layers; adopt citations and profiles (§4.1) |
| `SecretStr` masking | `Secret<T>` newtype, provenance without values, hidden env in help | Adopt clifacet's (§3.4) |
| Typed errors + exit codes | `Failure` kinds + `ExitPolicy` + JSON failure schema | Adopt the taxonomy (§3.4) |
| `TaskGroup`, streaming, supervision | `RunCx`, `Cancel`, `ProgressSink`, `Executor`, `--timeout` | Adopt the contracts (§4.2) |
| Entry-point plugins | Rejected; external binaries as a recipe | Offer both contracts (§4.4) |
| JSON Schema from signatures | `schema`, `write-skill`, **`mcp`** | Biggest gap in narthex (§3.3) |
| Testing not specified | `run_with`, scripted prompts, parity harness, property invariants | Adopt the harness (§5.6) |

Caveat: clifacet is pre-1.0 (ten releases in under a month) and its choices are shaped by Rust constraints — `clap` needs the whole tree at parse time, there is no module reflection, and compile-time scanning has a real cost. Treat it as prior art, not as a dependency.

---

## 3. Tier 1 — borrow from clifacet

### 3.1 Interaction policy: a pure decision, and refusal instead of downgrade

Replace "degrade gracefully" with an explicit, unit-testable decision.

```python
from narthex import App, Policy, Mode

app = App(
    name="myapp",
    policy=Policy.up_to(Mode.TUI).prefer(Mode.Interactive),
)

# pure: no terminal is opened, no prompter is built
plan = app.policy.resolve(Request.from_argv(argv), Capabilities.detect())
# -> Plan(mode=Mode.Interactive, frontend=...) | raises Refusal(exit_code=2)
```

Rules worth making invariants:

- `--interactive` means **ask or fail**; it never silently falls back to flags.
- A supplied value is **never re-asked**; a missing one is asked only when the plan permits it.
- A forbidden mode **never constructs a prompter**.
- `--yes` answers confirmations only.
- Prompts, forms and diagnostics go to **stderr**; stdout carries only requested data.

Why: silent degradation is what breaks scripts and agents, and a decision table is something you can test exhaustively.

### 3.2 Plan-first commands: dry-run by construction

Your doc says dry-run "should be a standard execution policy, not just a convention", then shows `if ctx.dry_run`. clifacet closes that gap with a value type: a `Plan` is steps plus deferred work, and `execute` is defined as `plan(input).execute()`, so the two paths cannot diverge.

```python
from narthex import command, Plan, Context

@command(effects="destructive")
async def reset(ctx: Context, db: Database = Depends()) -> Plan[int]:
    return Plan(
        steps=[f"drop schema {db.name}", "recreate schema", "seed fixtures"],
        work=lambda: db.reset(),          # never invoked under --dry-run
    )
```

- `--dry-run` prints the steps; with `--format json` it prints `{"dry_run": true, "steps": [...]}`.
- For incremental work: `await ctx.action("upload artifacts", upload)` logs `[DRY-RUN] upload artifacts` to stderr and skips the call.
- Test helper: `assert_dry_run_is_inert(app, argv)` — asserts the work closure was never called.

**Extension neither framework has: check mode.** Give `Plan` a structured diff (`create` / `update` / `delete` / `no-op`) and a `--check` flag that exits `2` when changes are pending — the Terraform pattern, which turns any command into a CI gate.

### 3.3 Agent-facing surfaces (the largest gap in narthex)

clifacet's decision-25 treats AI agents as a primary consumer. narthex already generates JSON Schema, so most of this is a thin frontend over the same command core:

```bash
myapp mcp                  # stdio JSON-RPC 2.0 tool server; every command is a tool
myapp mcp --http :8080     # streamable HTTP
myapp schema               # whole CLI as JSON Schema (args, defaults, env bindings, deprecations)
myapp write-skill --check  # regenerate SKILL.md; fail CI on drift
myapp users list --format json
```

- **Envelope:** `{"status": "ok", "data": …}` and `{"status": "error", "kind": "validation", "code": 2, "message": …, "hint": …, "docs": …}`.
- In JSON/MCP mode prompts are disabled; a missing required input becomes a structured validation failure. Progress becomes NDJSON on stderr or MCP `notifications/progress`. Each MCP call gets its own cancellation token.
- **`--agent` policy:** non-interactive, JSON, no colour or spinners, deterministic ordering, no telemetry, bounded timeout.
- **Effects classification:** `@command(effects="read" | "write" | "destructive")`; under the agent policy, destructive commands require `--yes` and optionally an `--idempotency-key`.
- Expose docs, examples and the config schema as MCP *resources*, not only tools.

### 3.4 Secrets by type, provenance without values, and a failure taxonomy

```python
from typing import Annotated
from narthex import Secret, Option

@command
async def deploy(
    token: Annotated[Secret[str], Option(env="MYAPP_TOKEN")],
    region: str = "eu-central-1",
): ...

ctx.provenance["token"]    # Origin(name="token", source=Source.ENV, secret=True)  -- no value field
ctx.provenance["region"]   # Origin(name="region", source=Source.DEFAULT, secret=False)
```

- `Secret[T]` redacts itself in `repr`, logs, errors, help text, provenance, telemetry and crash bundles; `expose()` is the only read, so every use is visible in review.
- Provenance is a record with no value field — it *cannot* leak — and it answers "which source won?" for `--explain-config`, `config explain KEY`, audit logs and parity tests.
- Ship a canary test: `assert_never_leaks(app, argv, canary="s3cret")` asserts the canary is absent from stdout, stderr and logs without printing it.
- Standardise failures: `kind ∈ {usage, validation, execution, cancelled}` with `ExitPolicy` defaults `0 / 2 / 2 / 1 / 130`, overridable per app. Never print a traceback unless `--debug`.

### 3.5 Lazy-by-contract dependencies, and hooks that survive a failed context

- **Guarantee:** `--help`, `--version`, usage errors, validation failures and declined prompts never construct dependencies, open connections or run startup I/O. Split startup into a pure parse phase and an I/O-capable run phase, and ship `assert_inert(app, ["--help"])`.
- **Hooks:** `before_run`, `after_success`, `after_failure(cmd, error, ctx: Context | None)` — `None` when context construction itself failed. This is the hook that releases locks and rolls back scratch state.
- **Keep narthex's graph**, but keep clifacet's boundary: user input and injected dependencies are different things; a `Depends` must never silently shadow a CLI parameter, and a handle must never become hidden global state.

### 3.6 Parity harness as a published API

```python
from narthex.testing import Parity, ScriptedPrompter, HeadlessTUI

Parity(app, "users.create", inputs={"name": "ada"}).run([
    ("flags",  ["users", "create", "--name", "ada"]),
    ("prompt", ScriptedPrompter(["ada"])),
    ("tui",    HeadlessTUI(keys=["a", "d", "a", "enter"])),
    ("mcp",    McpClient()),
]).assert_parity()          # same data, same exit code, same effects
```

Property invariants worth enforcing framework-wide: identical argv is deterministic; every argv exits with a documented code and no traceback; stdout never contains ANSI when piped; stderr never contains result data; `--dry-run` never performs effects.

---

## 4. Tier 2 — extend narthex's own ideas with clifacet's lessons

### 4.1 Config engine with citations, profiles and injectable sources

Keep the nine-layer precedence, but implement it as explicit `Source` objects with priorities, and make the winner explainable:

```text
$ myapp config explain database_url
database_url = postgres://prod/db
  ✓ env    MYAPP_DATABASE_URL                (priority 7)
  ✗ file   ~/.config/myapp/config.toml:12    [profile production]
  ✗ file   ./narthex.toml:4
  ✗ default (unset)

$ myapp --config missing.toml users list
Error: missing.toml: no such file        # a named missing file is an error; a missing default is not
```

- Line-level spans for TOML/YAML so errors cite `file:line: key: reason` (clifacet: `bad.conf:2: serve.port: invalid value '99999'`).
- Profiles via `--profile` / `MYAPP_PROFILE`; `--no-config`; command-path sections (`[db.migrate]`), with snake/kebab normalisation.
- `EnvSource` as an injectable protocol so tests never mutate `os.environ`.
- Unknown-key lint with "did you mean"; `config migrate --check` for versioned migrations; `config diff staging production`.
- Secret references by URI (`keyring://`, `op://`, `aws-sm://`) resolved by providers, so plain files hold references, not values.

### 4.2 Frontend-neutral progress and a cancellation contract

```python
ctx.progress.total(100)
ctx.progress.advance(25)
ctx.progress.message("downloading")
```

The protocol is owned by the framework; the look is owned by the frontend: Rich bar on a TTY, nothing when piped, NDJSON events in JSON mode, a gauge in TUI, MCP notifications.

Cancellation contract: first Ctrl-C trips `ctx.cancel` and starts a grace period; a second Ctrl-C or expiry aborts; exit `130`; streams are flushed; output already written is never rolled back; a cancelled command may keep its own message ("partial file kept for resume"). Add a global `--timeout` plus per-loader and per-dependency timeouts.

### 4.3 File-system routing with guardrails

clifacet measured discovery, shipped it, then removed it. Python's trade-offs differ (no compile step, cheap dynamic imports), so keep FS routing — but make the tree explicit enough to review:

- Lazy-import each command module so `--help` stays fast; keep an import budget in CI.
- Deterministic ordering and explicit override rules; detect collisions and orphan files in dev (`myapp routes`).
- `myapp commands --tree` prints the resolved tree; a routing snapshot test makes renames visible in diffs.
- Explicit registration stays a first-class equal, not a fallback.
- Discovery must work in wheels, zipapps and frozen builds (use `importlib.resources` / package metadata rather than walking `__file__`).

### 4.4 Plugins: two contracts, not one

clifacet rejected an in-process plugin API because a plugin's arguments could not be validated and it sat outside the mode contract. In Python, in-process plugins are natural — but keep the discipline:

- **In-process (entry points):** plugins contribute command *groups*, dependencies, renderers and completion providers. Built-ins are never shadowed, and collisions are reported rather than silently dropped. Global middleware, global flags and settings require an explicit app opt-in. Version compatibility is checked at load; `plugins list / info / doctor`; enable/disable in config.
- **External (`myapp foo` → `myapp-foo` on `PATH`):** document the forwarding table — argv verbatim, `--` consumed once, `--help` belongs to the plugin, exit status passed through, plugin path shown in help, and an option to refuse launch under a headless or agent policy.

---

## 5. Tier 3 — features neither framework has

### 5.1 `myapp explain <command>` — a debugger for a single run

narthex has enough machinery (routing, scopes, loaders, middleware, renderers, config layers) that "why did it do that?" becomes hard. One command answers it:

```text
$ myapp explain users list --limit 5
route        users.list  (commands/users/list.py:12)
mode         noninteractive  (ceiling=tui, prefer=interactive, caps=headless)
config       limit=5 <- argv · active=true <- default · database_url <- env MYAPP_DATABASE_URL
dependencies UserService <- users/_scope.py:8  (init 42 ms) · Database <- app.py:20 (init 310 ms)
loaders      none
middleware   logging -> audit -> command
renderer     table  (stdout is a TTY, width 120)
exit         0
```

Add `--json` for tooling and `--explain` as a global flag that prints the same report to stderr after any run.

### 5.2 Invocation bundles: record and replay

Loaders are the natural seam for mocking, so an invocation can be captured and replayed:

```bash
myapp --record run.json users list --limit 5
myapp replay run.json            # same argv, env, config, capabilities, prompt answers
```

The bundle holds argv, environment, config files, terminal capabilities, prompt answers and provenance — with secrets redacted by type. It doubles as a bug-report attachment and as a regression fixture; loaders can be served from HTTP cassettes.

### 5.3 Effects, audit and a safety policy

`@command(effects=..., idempotent=..., requires=[...])` feeds a policy engine: CI and agent runs may forbid destructive commands without `--yes`, require an idempotency key, or restrict which scopes may run at all. Audit entries record command, effects, provenance, plan steps and exit code — without values.

### 5.4 Journaled, resumable operations

`ctx.journal` persists step completion under a lock (PID file with stale detection), so `--resume` continues instead of restarting, and an idempotency key makes a repeated invocation a no-op. `Plan` steps may carry compensations, which gives you a saga-style rollback for multi-resource operations.

### 5.5 `narthex serve` — the same command core over HTTP

Your stack already includes FastAPI, and commands are deliberately shaped like endpoints. Mount the tree as REST endpoints sharing DI, loaders, renderers and schema, with OpenAPI generated from the same signatures. One command, four frontends: CLI, TUI, MCP, HTTP.

### 5.6 Contract test kit

Ship these as `narthex.testing` so every application inherits them:

- help and output snapshot tests;
- stream discipline (stdout = data, stderr = diagnostics);
- no ANSI when piped; no tracebacks by default;
- exit-code taxonomy;
- determinism for identical argv;
- `--help` never builds dependencies;
- `--dry-run` never performs effects;
- `--help` latency and import budget.

### 5.7 Shell integration

`myapp init <shell>` installs completions and optional aliases. Dynamic completion goes through a hidden `complete` command that returns JSON candidates with a short timeout and a small cache; the same async providers feed prompts, the TUI and MCP.

---

## 6. If you also want ideas for clifacet itself

- **MCP over streamable HTTP** in addition to stdio, plus MCP resources and prompts.
- **Composable middleware** — the three hooks do not compose; a chain would.
- **An opt-in `render` feature** (`table` / `json` / `yaml` / `csv`) that respects "output is application-owned" by being optional.
- **A `doctor` command** and an OpenTelemetry feature; structured logging is absent.
- **Parity for MCP mode** in the published harness.
- **A loader/caching layer** with per-invocation memoisation — the one narthex idea clifacet has no counterpart for.
- **An `explain` view** over provenance, plan and policy.

---

## 7. Process ideas worth copying

- **Decision records with evidence.** Each clifacet decision has a *Measured* section: prototypes compiled, costs counted, then accepted, amended or rejected with a dated note. Do this for narthex's contentious choices — routing, plugin contract, config precedence, sync vs async.
- **Acceptance examples, not demos.** `backlog-lite` wraps somebody else's CLI; `http-lite` is an async client against a mock server. Both prove the published API from outside.
- **Docs as a checked contract.** Links, anchors, snippets, public paths and prose are verified in CI; reference pages are generated; `write-skill --check` catches drift. For narthex: generate the command reference from the schema and fail CI when it drifts.
- **Reversals are documented, not hidden.** Discovery was built and then retired with a stated reason. A framework that can say "we tried X and removed it because Y" earns trust.

---

## Sources

- Repository and README: <https://github.com/Archont561/clifacet>
- Changelog: <https://github.com/Archont561/clifacet/blob/main/CHANGELOG.md>
- Decision records: <https://github.com/Archont561/clifacet/tree/main/backlog/decisions>
- Documentation source: <https://github.com/Archont561/clifacet/tree/main/docs/content/docs>
- Examples: <https://github.com/Archont561/clifacet/tree/main/examples>
- Library source: <https://github.com/Archont561/clifacet/tree/main/crates/clifacet/src>
