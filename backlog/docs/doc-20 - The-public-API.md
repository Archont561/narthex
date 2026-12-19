---
id: doc-20
title: The public API
type: specification
---

# The public API

What `narthex` promises, and what it does not. The promise is narrow on purpose: a
prototype that has not been ported cannot also promise its whole source tree.

**The rule.** A name is public if, and only if, it is listed here. Everything under
`narthex/` that is not listed is internal: it may be renamed, moved or deleted in a
patch release, without a deprecation and without a note. `tests/test_api.py` reads the
list below and fails if it drifts, so the promise is checked rather than remembered.

## 1. `narthex` — the whole of the top-level promise

Twenty-seven names. Import them from `narthex`, never from where they live.

### Declaring an app

| Name | What it is |
|---|---|
| `App` | the root of the tree; `App(name, help=..., ctx=..., settings=..., output=..., templates=...)` |
| `CommandGroup` | a sub-app: `app.include(CommandGroup("admin", ...))` |
| `AppContext` | the type a handler annotates `ctx` with; `AppContext[Settings]` carries the settings model |
| `Plan` | the type a handler annotates `plan` with; `plan.step(text, fn, *args)` runs `fn` and returns its result, and records `text` instead in a dry run |
| `Field` | an input in a settings model |
| `Argument` | a value typed by position |
| `Option` | a value typed after a flag, with `env=`, `prompt=`, `help=` |
| `Depends` | a dependency: `tool: str = Depends(get_tool)` |

The `Argument`/`Option` split is enforced when the app is built: a parameter that
would become `--name` but is declared `Argument()` is a startup error naming
`Option`, and the other way round. That is the commitment: **help and parser cannot
disagree**, because both come from one declaration.

### Values and results

| Name | What it is |
|---|---|
| `Outcome` | what a hook declares it saw: the record, or the error |
| `Origin` | where an input's value came from (argv, env, prompt, default) — no value in it |
| `Secret` | `Secret[str]`: prints `********`, never in a record or an error |
| `converter` | `@converter(date)`: how a token becomes a type the framework does not know |
| `codec` | the text, JSON and config-file form of a value |

### The three services

| Name | What it is |
|---|---|
| `Settings`, `get_settings` | the settings service; `Depends(get_settings)` |
| `Agent`, `get_agent` | the agent surface; `Depends(get_agent)` |
| `Shell`, `ShellKind`, `get_shell` | the terminal; `Depends(get_shell)` |
| `get_host` | the invocation's host: its streams, its terminal, its width |

`get_settings`, `get_agent`, `get_shell` and `get_host` are the four dependencies the
framework provides; each has a service behind it that `app.dependency_overrides`
replaces in a test.

### Errors — five of them, and what their exit codes mean

| Name | Code | When |
|---|---|---|
| `UsageError` | 2 | the line was wrong: an unknown option, a value that does not convert, a missing input |
| `Refused` | 3 | the framework declined: a secret on the command line, a check that failed |
| `NotFound` | 4 | the thing named does not exist |
| `Conflict` | 5 | the request contradicts the state |
| `StartupError` | 1 | the app does not build: a bad declaration, a missing extra, `narthex check` finding a problem |
| `OutputError` | 1 | writing the text raised: a closed pipe, a stream that is gone |
| `NarthexError` | 1 | the base; every one above is one of these, and an app's own subclass is 1 until it says otherwise |

An error that is **not** a `NarthexError` reports as 1 too, with the traceback under
`--debug`. The framework's own statuses -- 0, 2, 130 and 141 -- cannot be claimed by
a subclass: `OWED_CODES` says so, and a class that takes one is refused. 141 is a
closed pipe, and is why `app | head` is not an error report.

A `SystemExit` raised by a handler passes through untouched — code and all, nothing
printed — which is what wrapping another command line needs
(`examples/wrapper/`). An exception the framework does not know is a bug in the app
and reports as exit 1 with `--debug` giving the traceback.

### Packaging

`App(name, help=..., ctx=..., settings=..., agent=..., shell=..., output=...,
templates=..., help_template=...)` is the whole constructor; `ShellKind` is
`bash`, `zsh`, `fish` or `powershell`.

## 2. `narthex.testing` — the second promise, and a small one

| Name | What it is |
|---|---|
| `run(app, *argv, ...)` | run one command line; returns a `Result` |
| `Result` | `.code`, `.records`, `.out`, `.err`, `.record` |

`run` takes `stdin=`, `env=` (empty by default, so a developer's environment does not
leak into a test), `interactive=`, `cwd=`, `width=`, `replace=` (dependency
overrides, restored afterwards), `clock=` and `tty=` (`tty=False` is a pipe, and then
a record is tab-separated).

This module is for testing an app, so its breakage is a smaller sin than the
framework's, but it is promised: a test suite written against it keeps working.

## 3. What the app's own command line promises

Not Python names, and promised just as firmly, because a shell script may depend on
it:

- **The root flags** `-h/--help`, `--json`, `--table`, `--dry-run`, `--no-input`,
  `-y/--yes`, `--set KEY=VALUE`, `--debug`, `--no-color` — spelled as written, in any
  position before `--`, and their meanings as written in
  [`doc-18`](doc-18%20-%20The-argv-grammar.md).
- **The argv grammar** in `doc-18` as a whole: what a positional is, `--`, negative
  numbers, precedence of argv over env over default, and the variadic of §5.1. This
  is the one thing the Rust port must reproduce exactly, so it is the one thing the
  freeze is really about.
- **The exit codes** in the table above.
- **`narthex check`**: the command keeps working across versions. That is the single
  commitment the prototype made before this document existed.
- **The IR** (`narthex ir`) is *not* promised: it carries `"ir": 1` -- `IR_VERSION`, in
  `core.declarations.base` -- so a consumer can check what it is reading, and the
  shape may change with that number. This is the current function-renderer format;
  former versions 2–4 are obsolete and are not migrated.

## 4. What is internal

Everything else, including all of these, which are importable and used in the test
suite but are not part of the promise:

| Internal | Why it is not promised |
|---|---|
| `narthex.runtime.*` — the engine, `Invocation`, the argv walk and parse, `Host` | one invocation's machinery; `run` in `narthex.testing` is the supported way to drive it |
| `narthex.output.*` — `Output`, `PlainOutput`, `RichOutput`, `tsv`, `blocks`, `help` | the port `App(output=...)` takes is the *shape*, not these implementations; `ctx.output`, `ctx.table`, `ctx.tree`, `ctx.render` are the supported surface |
| `narthex.core.*` — the declarations behind `App`, `Node`, the IR, `Problem` | the declarations are the syntax you write; the objects they build are not a second API |
| `narthex.settings` beyond `Settings`/`get_settings` | the config commands' internals |
| `narthex.agents` beyond `Agent`/`get_agent`, `narthex.shell` beyond `Shell`/`ShellKind`/`get_shell` | the MCP server and completion generators, invoked through the app |
| `narthex.extras` — `EXTRAS`, `require`, `missing` | the mechanism behind an extra being absent; the *error message* it produces is promised |
| `narthex.cli` | `narthex`'s own command line; its behaviour is promised (§3), its modules are not |
| Everything in `ctx` not listed in §5 | see below |

### `ctx`: the methods a handler may rely on

`AppContext` is a large object with a small promised face. These are the methods an
app may call and expect to keep:

`ctx.output(value)`, `ctx.render(value)`, `ctx.render_template(name, value=..., **context)`,
`ctx.table(...)`, `ctx.tree(value)`, `ctx.style(...)`, `ctx.console.print(...)`,
`ctx.console.rule(...)`,
`ctx.progress(...)`, `ctx.ask(...)`, `ctx.pick(...)`, `ctx.confirm(...)`,
`ctx.dry_run()`, and the properties `ctx.app`, `ctx.command`, `ctx.argv`, `ctx.env`,
`ctx.cwd`, `ctx.settings`, `ctx.dry`, `ctx.json`, `ctx.width`, `ctx.color`,
`ctx.clock`, `ctx.cancelled`, `ctx.plan`, `ctx.overrides`, `ctx.origins`,
`ctx.origin(name)`.

Anything else on `ctx`, public-looking or not, is internal: it is either machinery
that will move (the invocation is reachable through `get_host`, which is promised)
or an implementation detail of the helpers above.

## 5. What "frozen" means here, and what it does not

Frozen means: **no release removes or re-spells a name in §1 or §2, or changes a
behaviour in §3, without a written decision in the changelog and a version that says
so.** It does not mean the prototype will not change — the status line says it will.
It means the change will be *loud*.

Additive change is not breaking: a new name, a new keyword argument with a default, a
new command. Removing one, renaming one, or changing what it returns is breaking.

## 6. How a second implementation keeps up

The Rust port must reproduce §3, and only §3: the argv grammar, the root flags, the
exit codes, and the text views' structure. §1 is Python's way of declaring those
things; another language declares them its own way. That is why `doc-18` and
`doc-19` (the IR) are written out in full and this document is not: **the grammar is
the contract, the spelling is not.**
