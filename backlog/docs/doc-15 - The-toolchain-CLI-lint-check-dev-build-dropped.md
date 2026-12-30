---
id: doc-15
title: 'The toolchain CLI: lint, check, dev (build dropped)'
type: specification
created_date: '2026-12-03T23:04:30Z'
updated_date: '2026-12-03T23:25:50Z'
---

# The toolchain CLI: lint, check, dev (build dropped)

> **Rescoped on 2026-12-10: there is no `narthex build` and no HTTP surface.**
> narthex is Python only (decision-27), so the launcher, the target matrix, the
> native tools (`cargo`, `maturin`, `napi build`, Bun) and the signing and
> packaging half of this note describe nothing that exists or will. `build`
> existed to produce a launcher and a wheel per target; with no second engine
> there is nothing to be fast *of*, and `pip install` is the packaging story.
> The HTTP half (§1's "HTTP surfaces", the REST examples, `openapi` drift) is out
> of scope by decision-26: commands only, ever, with MCP tools as the second
> surface. What remains true, and is what this note is worth keeping for, is the
> idea that the IR lets the toolchain lint the *interface* rather than the
> source -- `narthex lint`, `narthex check`, `narthex manifest --check`,
> `narthex routes`, `narthex deps`, `narthex explain` and `narthex dev` all
> exist. §3 (lint and check) is the design they follow; §5 (dev) is too, except
> its HTTP half -- `--serve` and the REST lines in its interface diff -- which is
> out of scope for the same reason. The `narthex upgrade` command also exists, but
> currently reports `IR 1: no codemods to apply`; the migration behavior described
> later is design intent, not delivered behavior.
>
> **Update 2026-12-18: decision-28 supersedes the Python-only conclusion.** The
> Rust core and PyO3 binding now exist, and the portable engine is implemented.
> The launcher and `narthex build` remain unimplemented design work (TASK-42);
> the paragraphs below record the earlier scope decision rather than current
> availability.
>
> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

Design note: the framework ships its own command-line tool for people who author CLIs and HTTP surfaces. It is the third layer — runtime (core) → authoring API → toolchain — and it exists because the schema IR makes the framework a compiler for command-line programs.

The framework and its CLI are called `narthex`.

---

## 1. Why this is possible

A generic linter sees Python or TypeScript. The framework sees the **interface**: which commands exist, what each parameter means on the CLI and over HTTP, which values are secret, which commands are destructive, which are streaming, what each returns. That lets it check things no other tool can:

- a destructive command exposed over HTTP with no confirmation path;
- a secret parameter that would end up in a query string;
- a command that reads `stdin` directly, which works in a terminal and fails over REST;
- two commands that resolve to the same method and path.

The same IR drives the build (manifest plus launcher) and the dev console. The toolchain is thin orchestration: it calls maturin, cargo, `napi build` and Bun rather than replacing them.

The `narthex` CLI should itself be a narthex application built with the Rust macros. If the framework cannot express its own tool, the framework is wrong.

---

## 2. Commands at a glance

| Command | What it does |
| --- | --- |
| `narthex new myapp` | scaffold a project: layout, `narthex.toml`, CI workflow |
| `narthex add command users/search` | create a module with correct imports and registration |
| `narthex dev` | watch, reload, playground, HTTP dev server, subterminal with the CLI injected |
| `narthex lint` / `narthex check` | rule checks; `check` adds manifest drift, OpenAPI drift and contract tests |
| ~~`narthex build`~~ | ~~manifest, launcher, package, sign — per target~~ **dropped: there is no launcher and no second engine to package (decision-27)** |
| `narthex manifest [--check]` | emit or verify the IR manifest (`narthex.json`, the same bytes a launcher embeds); `--check` is the drift check that rule C001 names |
| `narthex routes` | print the resolved tree for the CLI and for HTTP |
| `narthex deps [--why T]` | dependency graph, scopes, init cost |
| `narthex explain <cmd> …` | what a run would do, without doing it |
| `narthex openapi` / `narthex asyncapi` | generate interface documents |
| `narthex test` / `narthex bench` | contract suite; startup and latency budgets |
| `narthex docs` | command reference (Markdown, man pages) from the IR |
| `narthex upgrade` | reports the current IR version; currently there are no codemods (the migration design below is not implemented) |
| `narthex lsp` | diagnostics and quick fixes in the editor |
| `narthex doctor` | toolchain and environment checks |

---

## 3. `narthex lint` and `narthex check`

### 3.1 How it works

1. Load the IR — from the manifest when one exists (no import, no side effects, milliseconds), otherwise by importing the app in a sandboxed subprocess with a timeout.
2. Run **IR rules** in the Rust core. They are identical for Rust, Python and TypeScript projects.
3. Run **language rules** in the binding — for Python, an AST pass over command modules.
4. Report diagnostics with source spans; apply fixes when asked.

### 3.2 Rule catalogue

Severity: `E` error, `W` warning, `I` info. `Fix` means `narthex lint --fix` can rewrite it.

**Interface and flags (`F`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| F001 | command has no docstring summary (empty help) | W | no |
| F002 | return annotation missing, `Any` or `None` without `status=204` | E | no |
| F003 | parameter type is `Any` or an untyped `dict` | E | no |
| F004 | flag collides with a built-in (`--help`, `--version`, `--format`, `--json`, `--dry-run`, `--yes`, `--verbose`, `--quiet`, `--debug`, `--profile`, `--config`) | E | yes |
| F005 | short flag collision, or `-h` / `-V` reused | E | yes |
| F006 | two names collide after normalisation (`user_id`, `user-id`, `userId`) | E | yes |
| F007 | more than three positional arguments | W | no |
| F008 | boolean option with a default and no negation (`--active` without `--no-active`) | I | yes |
| F009 | `*args` / `**kwargs` in a command signature | E | no |
| F010 | mutable default is a shared literal | W | yes |

**Cross-surface purity (`X`)** — the rules that keep one declaration valid everywhere

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| X001 | command writes to stdout/stderr directly (`print`, `sys.stdout`) | E | no |
| X002 | command reads stdin directly (`input()`, `sys.stdin`) | E | no |
| X003 | command reads `os.environ` instead of `ctx.env` or settings | W | no |
| X004 | command inspects `sys.argv` or `isatty()` | E | no |
| X005 | blocking call in an async command (`time.sleep`, sync I/O) | E | no |
| X006 | bare `asyncio.create_task` outside a task group (leaks on cancel) | W | no |
| X007 | swallows `KeyboardInterrupt` or `CancelledError` | E | no |
| X008 | import-time I/O or side effects in a command module | E | no |
| X009 | command mutates module-level state | W | no |
| X010 | return value has no serialisable schema | E | no |

**Security (`S`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| S001 | secret parameter bound to a CLI argument or query string | E | no |
| S002 | `effects="destructive"` without a confirmation path | E | no |
| S003 | HTTP-exposed command with no `requires=` and no app-level auth | E | no |
| S004 | `effects="write"` reachable with a safe method | E | yes |
| S005 | path parameter used as a filesystem path without traversal checks | E | yes |
| S006 | config file holding secrets is group- or world-readable | E | no |
| S007 | unbounded list command exposed over HTTP (no `limit`) | W | no |
| S008 | long-running command exposed without a timeout | W | no |

**HTTP (`H`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| H001 | two commands resolve to the same method and path | E | no |
| H002 | path placeholder missing from the signature, or a positional parameter not in the path | E | yes |
| H003 | safe method with body-bound parameters | E | yes |
| H004 | streaming command exposed without `text/event-stream` | E | yes |
| H005 | interactive command exposed over HTTP with no non-interactive path | E | no |
| H006 | duplicate `operationId` or tag casing | W | yes |
| H007 | create command without `status=201` | I | yes |

**Dependencies and lifecycle (`D`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| D001 | dependency cycle | E | no |
| D002 | injected type has no provider in any visible scope | E | no |
| D003 | wider-scoped provider depends on a narrower-scoped one | E | no |
| D004 | provider yields a resource it never closes | W | no |
| D005 | startup hook does I/O that `--help` or `openapi.json` needs | E | no |
| D006 | unused injected dependency | I | yes |

**Routing (`R`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| R001 | orphan module (file exists, nothing registers it) | W | no |
| R002 | duplicate command path | E | no |
| R003 | `users.py` and `users/` both present | E | no |
| R004 | leaf module with more than one command | W | no |
| R005 | command name is reserved (`help`, `serve`, `mcp`, `schema`, `openapi`, `dev`) | E | yes |
| R006 | `_scope.py` imports a sibling command module | W | no |

**Consistency and docs (`C`)**

> **Wired on 2026-12-07.** C001 is now reported by `narthex check` as
> `manifest-or-stale`, and `narthex manifest --check` still reports the same
> drift as a refusal (exit 5) for a build that wants to stop at it. The two
> share one comparison, `manifest.difference`, so they cannot disagree.
>
> It is deliberately **not** a member of `RuleSet`. A rule there is asked about
> a *shape* -- a command, a group, an input -- and it is asked by `lint(document)`
> too, on a document read from somewhere that has no directory beside it. C001
> needs a shape *and* a file next to it, so it is asked once, of the app, by
> `Toolchain.check`, which is the command that has a directory. To force it into
> the set would be a rule whose `applies` is false for everything except a root
> that happens to carry a path.
>
> A project with **no** `narthex.json` is not in drift: a manifest is written
> when it is asked for, not on every run, so a tool that was never given one has
> not failed. An app that does not build reports its declaration problems and no
> manifest finding -- one mistake, one finding.

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| C001 | manifest is stale relative to the code | E | yes |
| C002 | committed OpenAPI snapshot differs from the generated one | E | yes |
| C003 | docstring example references an unknown flag | W | yes |
| C004 | deprecated command without `removed_in` | W | no |
| C005 | two exception classes share a `code` | E | no |
| C006 | custom exit code collides with a framework category | W | no |

**Performance and packaging (`P`, `K`)**

| ID | Rule | Severity | Fix |
| --- | --- | --- | --- |
| P001 | command module imports a heavy package at module scope | W | no |
| P002 | `--help` exceeds the startup budget (measured) | W | no |
| P003 | manifest exceeds its size budget | I | no |
| K001 | plugin name collides with a built-in command | E | no |
| K002 | declared target has no prebuilt native artifact | E | no |
| K003 | interpreter or ABI outside the declared support range | E | no |

### 3.3 Diagnostics, configuration, outputs

```text
error[S002]: destructive command has no confirmation path
  --> myapp/commands/users/delete.py:12:1
   |
12 | @command(effects="destructive")
   | ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^ declared destructive
   |
   = why: over HTTP every request gets 409 unless the client knows to send X-Confirm
   = help: call `await ctx.confirm(...)` before the first mutation, or use `@confirm(...)`
```

```toml
# narthex.toml
[lint]
select = ["F", "X", "S", "H", "D"]
ignore = ["F008"]
deny = ["S001", "S002", "X001"]      # cannot be suppressed

[[lint.overrides]]
paths = ["myapp/commands/internal/**"]
select = ["F"]
```

```python
@command(effects="destructive")  # narthex: ignore[S002] — gateway enforces confirmation
```

Outputs: rustc-style text, `--format json`, SARIF for code scanning, and `narthex lsp` for editors with quick fixes for the `Fix` column. `narthex check` is the one CI command: lint, manifest drift, OpenAPI drift, contract tests.

---

## 4. `narthex build`

> **Historical design, reopened in part by decision-28.** This section records the
> launcher fast path and per-target artifact matrix proposed under decision-27's
> Python-only interval. The Rust core now exists, but `narthex build` and the native
> launcher are not implemented; TASK-42 tracks that work. `narthex manifest` still
> writes the IR bytes a future launcher could embed, which is why §2's row survives.

```bash
narthex build                                   # host target, release
narthex build --target all                      # every target in narthex.toml
narthex build --target linux-x86_64-gnu --bundle-python
narthex build --check                           # artifacts exist, hashes and signatures match
```

### 4.1 Pipeline

1. **Resolve** the tree to IR (import once, or use the manifest with `--frozen`).
2. **Validate**: rules marked `deny` fail the build.
3. **Emit the manifest** and embed it in the launcher. This is where the fast path from the architecture note becomes real.
4. **Build native pieces**: launcher with cargo, wheel with maturin, addon with `napi build`.
5. **Assemble** the artifact for each target.
6. **Finish**: strip, checksums, SBOM, signature, reproducible archive.
7. **Record** `dist/build-manifest.json`: toolchain versions, IR hash, artifact hashes.

### 4.2 Targets and artifacts

| Authoring language | Artifacts | Tools |
| --- | --- | --- |
| Rust | static or dynamic binary per triple | cargo, `cargo-zigbuild` for cross |
| Python | `abi3` / `abi3t` wheel + console script; launcher + wheel directory; optional self-contained directory with a relocatable CPython | maturin, manylinux and musllinux containers |
| TypeScript | `.node` + loader + platform packages; single file via `bun build --compile` or Node SEA | `napi build --platform`, Bun, postject |

```toml
[build]
targets = ["linux-x86_64-gnu", "linux-aarch64-gnu", "darwin-arm64", "darwin-x86_64", "windows-x86_64-msvc"]
artifacts = ["launcher", "wheel", "bundle"]

[build.bundle]
python = "3.13"
```

A single static binary with embedded CPython is not achievable today because of libpython linkage; `--bundle-python` produces a directory (or a self-extracting archive), not one file.

### 4.3 Trust and reproducibility

- Deterministic archives: sorted entries, fixed mtime, `SOURCE_DATE_EPOCH`, `--locked` dependency resolution.
- SHA-256 per artifact, CycloneDX or SPDX SBOM, signing with cosign/Sigstore or GPG.
- The IR hash is recorded, so a build can be tied to the exact interface it exposes.

---

## 5. `narthex dev`

```bash
narthex dev                          # playground: tree, argv, IR, trace
narthex dev --serve                  # HTTP dev server with reload
narthex dev --cli                    # subterminal with the app's CLI injected (§5.5)
narthex dev --watch --run "users list"
narthex dev --mock fixtures/         # stub loaders
narthex dev --trace                  # pipeline trace per invocation
```

### 5.1 Playground

A three-pane console: the command tree on the left, an argv line with completion from the IR in the middle, and the last invocation's trace on the right — route, policy decision, config provenance, dependency init timings, loaders with cache hits, middleware chain, renderer chosen, exit code.

### 5.2 Reload with an interface diff

On change, a supervisor rebuilds the IR and shows what changed **in the interface**, not just in the code:

```text
~ users list      limit: ge 1 → ge 1, le 100
+ users search    GET /v1/users/search
- users export    removed (CLI and HTTP)
```

Hot-reloading Python modules in place is unreliable, so the worker restarts; the supervisor keeps the session and the diff.

### 5.3 HTTP dev server

Serves the API with auto-reload, `/openapi.json`, a vendored docs UI, a request log, and an SSE and WebSocket inspector. Every request can be copied as `curl`, and every CLI invocation as `curl` — and the reverse. That translation is the clearest demonstration that both surfaces come from one declaration.

### 5.4 Mocks, record, trace

Loaders are the seam: `--mock` serves them from fixtures, `--record` captures real results as fixtures, and replay reproduces an invocation without the network.

### 5.5 CLI mode: a subterminal with the CLI injected

`narthex dev --cli` starts the developer's own shell as a child of the dev tool and injects the app's CLI under its real name. Inside it the app is called the way it will be called in production, while every invocation runs in the dev environment: the selected profile, mocks and fixtures, trace, and reload on change. It is the shell-first counterpart of the playground: the playground is for reading the interface, CLI mode is for working.

```bash
narthex dev --cli                                  # shell with myapp injected
narthex dev --cli --serve                          # …and the HTTP dev server in the background
narthex dev --cli --worker --mock fixtures/ --trace
narthex dev --cli --profile local
```

```text
$ narthex dev --cli
narthex dev — myapp injected · profile local · mocks fixtures/ · trace on
session log: /tmp/narthex-dev-4821/session.log · type 'exit' to leave

$ myapp users list --json | jq '.[0].name'
"Ada"
$ myapp users delete 42                 # prompts: stdin is a real terminal
$ myapp users list --limit 0            # usage error, exit 2
$ narthex explain users list            # same app, same profile
$ exit
```

### What is injected

- **A shim per console-script name** from the manifest, in a session directory prepended to `PATH`: `myapp` runs `exec "$NARTHEX_DEV_BIN" dev-exec -- "$@"`. `dev-exec` is an internal verb: it applies the session settings, reloads if sources changed, runs the command and forwards the exit code. Because the shim `exec`s, Ctrl-C reaches the app directly and cancellation exits 130.
- **Environment**: `NARTHEX_DEV=1` (marker), `NARTHEX_DEV_BIN`, `NARTHEX_DEV_SESSION`, `NARTHEX_DEV_LOG`, `NARTHEX_DEV_SOCK` (daemon mode), plus `NARTHEX_PROFILE`, `NARTHEX_MOCK_DIR` and `NARTHEX_TRACE` for the session's settings. The `NARTHEX_DEV_` prefix keeps the dev tool's variables clear of the `NARTHEX_*` names that option binding uses; an option whose env name starts with `NARTHEX_DEV_` is a lint warning.
- **Shell start-up**: `$SHELL` is started with an init file that sources the user's own configuration first and then the injection — `bash --rcfile`, `ZDOTDIR` for zsh, `fish --init-command`, `pwsh -NoExit -File`. The injection is idempotent, so shells started inside the session are safe. Nothing is written to the user's rc files, and the session directory is removed on exit.
- **Completion**: the static completion script is generated from the manifest into the session directory and sourced; dynamic completion goes through the shim.

### Two levels

| Level | How the shell runs | What it buys | Cost |
| --- | --- | --- | --- |
| 1. Inherited terminal | the shell inherits the dev tool's stdio | a real TTY for the app: prompts, colour, width, signals; nothing new to learn | no room to draw around the shell |
| 2. Owned PTY | the dev tool allocates a pty (ConPTY on Windows) and relays it | reload notices and the interface diff above the prompt, a live trace pane, the command tree beside a real shell | raw mode, resize forwarding, redraw without disturbing the input line |

Level 1 is the first implementation. Level 2 turns the playground's argv line into a real shell.

### Reload

`dev-exec` compares the watched sources with the last load on every invocation. If they changed it re-imports or rebuilds, prints one line on stderr (`narthex: reloaded 3 files`) and, when the IR changed, the interface diff from §5.2. Nothing goes to stdout. In Level 1 there is no state between invocations; a background dev server that keeps the app warm and takes invocations over `NARTHEX_DEV_SOCK` is the daemon transport of doc-10 and comes later.

### Composition and limits

- `--serve` and `--worker` run as background services of the same session. Their output goes to `$NARTHEX_DEV_LOG` in Level 1 (tail it from inside the shell) and to a pane in Level 2.
- Policy is not relaxed: confirmations still prompt, because stdin is a terminal; `--yes` stays an explicit choice; a destructive command piped into `head` still refuses.
- A shim shadows only the app's console-script names. If one collides with a shell builtin or with `narthex`, the session refuses to start.
- A nested `narthex dev --cli` refuses unless `--nested`.
- Trace, provenance and the session log keep redaction.

**Why not a REPL**: a narthex-owned prompt over the command tree (doc-10) gives completion and a structured trace, but no pipes, redirection, globs or other tools. The subterminal keeps the real shell. A REPL can still arrive later as an ordinary command, `myapp repl`.

**Tests**: a pty harness types `myapp users list --json`, checks stdout and exit 0, then `exit` and checks that the session directory is gone. Passthrough cases: a usage error exits 2, Ctrl-C exits 130, a prompt appears on the TTY and refuses when piped, an edit is picked up by the next call, mocks and trace apply, and a secret reaches neither the trace nor the log. Shell matrix: bash, zsh, fish, pwsh.

---

## 6. How the CLI ships

| Language | Distribution | Entry point |
| --- | --- | --- |
| Python | the framework wheel (native extension + console script) | `narthex` |
| TypeScript | `@narthex/cli` with a `bin` | `narthex`, `npx narthex` |
| Rust | `narthex-cli` crate | `cargo narthex` |

Three practical rules:

- **Run in the project's environment.** A globally installed `narthex` imports the wrong packages. The entry point is a small launcher that finds the project root and interpreter (`.venv`, `VIRTUAL_ENV`, `uv`) and re-executes there.
- **Dispatch to the pinned version.** If the project pins a different framework version, re-exec that one rather than linting against the wrong rules.
- **Bootstrap must survive a broken framework.** The launcher, manifest reading and `doctor` stay in the Rust core with no dependency on the host package.

---

## 7. Risks

1. **Scope creep into a build system.** Orchestrate maturin, cargo and Bun; do not reimplement packaging, signing or cross-compilation.
2. **Importing the user's app has side effects.** Prefer the manifest; otherwise sandbox the import with blocked network and filesystem writes, plus a timeout.
3. **False positives.** Keep stylistic rules at warning level, require a reason for suppressions, and make `deny` a short list.
4. **Rule churn across versions (design intent, not implemented).** The proposal expects rules to be versioned with the framework and `narthex upgrade` to migrate configuration; the current command reports IR 1 and no codemods.
5. **A toolchain is a maintenance commitment.** It needs its own tests, docs and release cadence. Ship `lint` first, then `dev`, then `build`.
6. **A dev session changes the environment.** `--cli` injects `PATH`, environment variables and a shell init file. It is opt-in, prints what it injected, writes nothing to the user's rc files and removes its session directory on exit.

---

## 8. Order of work

1. `narthex manifest`, `narthex routes`, `narthex lint` with the `F`, `X` and `S` rules — these pay for themselves immediately and validate the IR.
2. `narthex check` for CI, and `narthex lsp` once fixes exist.
3. `narthex dev` with reload, interface diff and trace; then `--cli`, which needs only a session directory, a shim, init files and the internal `dev-exec` verb.
4. `narthex build` for the launcher and wheel on the host target; then the target matrix, signing and SBOM.
5. `narthex new`, `narthex add`, `narthex upgrade`, `narthex docs`.
