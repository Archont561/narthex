---
id: decision-26
title: 'v0.1 scope revised: CLI-only core with sub-apps and Depends'
date: '2026-12-04T20:10:34Z'
status: proposed
---

# Context

<!-- SECTION:CONTEXT:BEGIN -->
decision-2 (accepted) defines v0.1 as a usable CLI library. The prototype at the workspace root (narthex/ and app/) and the design discussion that followed it settled a smaller and different shape for the first release. This decision records that shape and revises decision-2. Background: doc-16 (prototype first, then port), doc-2 (plan).
<!-- SECTION:CONTEXT:END -->

# Decision

<!-- SECTION:DECISION:BEGIN -->
v0.1 is a CLI-only framework: input, handler, output. No TUI, HTTP or desktop surface.

In:

- App is the only container. Sub-apps nest with `app.include(sub, name=None, dependencies=())`. Commands are registered on an app with `@app.cmd`; there is no group concept and no unbound `@cmd`.
- Inputs are plain annotated parameters with `field(initial, *, prompt=None, help=None, secret=False, default_factory=None)` in the default position. `field()` with no initial value means required. A missing required input is prompted on a TTY and is a usage error otherwise; the widget follows the type (confirm for bool, select for Literal/Enum, checkbox for a list of choices, password for secret, text otherwise).
- Dependencies are `Depends(callable)` in the default position: resolved depth-first, cached once per invocation, with `yield` dependencies wrapping the handler (enter after parse, exit in `finally`). `App(dependencies=[...])` applies gates to a whole app. There is no service registry.
- `App(ctx=Ctx)` names an `AppContext` subclass. The framework creates one instance per invocation and injects it by annotation into commands and dependencies. It carries `output(value, *, columns=None)` on stdout (JSON under `--json`, NDJSON over several calls), `console` on stderr, `ask`, `confirm` (honours `--yes`, refuses without a TTY) and `dry_run()` as a context manager yielding a plan.
- Commands return `None`; a non-`None` return annotation is a startup error. The framework maps exceptions to exit codes: 0 for success and help, 2 for usage, `NarthexError.exit_code`, 1 for anything else, 130 for interrupt; tracebacks only with `--debug`.
- `App(settings=Settings(Model, global_path=..., file_format="toml"|"yaml"))` adds the reserved `config` sub-app (`path`, `list`, `get`, `set`, `init`). Layers, low to high: defaults, global file, local file, env (`MYAPP_<KEY>`), `--set key=value`. Files are discovered walking up from the working directory and checked against the model; secrets are masked.
- `App(agent=Agent(...))` adds the reserved `agents` sub-app with `mcp` (serve the commands as MCP tools over stdio) and `skill` (print the skill document).
- Root flags: `--help`, `--json`, `--dry-run`, `--no-input`, `--yes`, `--set`, `--debug`.

Out: schemas, events, tasks, hooks, groups, a service registry, renderers, `@cmd.input`, `@cmd.output`, TUI, HTTP, desktop.
<!-- SECTION:DECISION:END -->

# Consequences

<!-- SECTION:CONSEQUENCES:BEGIN -->
- decision-2's "commands return data rendered as table, JSON or plain" and "middleware" are replaced by `ctx.output` and `Depends`, and its "config files: out" becomes in. decision-9's providers keyed by the annotated type become keyed by the callable.
- The prototype under `narthex/` and `app/` implements the superseded shape (schemas, renderers, groups, services, tasks, hooks, TUI) and does not match this decision.
- doc-2, doc-6, doc-14 and the M1/M2 tasks were written for the old scope and need review; this decision does not change them. By title, the tasks that no longer fit are TASK-6 (renderers spec), TASK-7 (DI spec), TASK-12 (registry and introspection), TASK-15 (renderers), TASK-18 (DI and Context) and TASK-19 (middleware chain). Not planned anywhere yet: sub-apps, `Depends`, `AppContext`, settings and `config`, `agents` with `mcp` and `skill`.
- Typed results are gone. In-process callers get `(exit_code, output_records)` from `app.invoke`.
- `ctx.console` must stay a small engine-owned API so a Rust or TypeScript engine can match it. `config` and `agents` run inside the engine, so the IR needs a builtin command kind.
<!-- SECTION:CONSEQUENCES:END -->

# Alternatives

<!-- SECTION:ALTERNATIVES:BEGIN -->
- Keep the larger v0.1 of decision-2 (schemas, renderers, middleware, returned data).
- Keep groups as a first-class concept with class-level injection; replaced by sub-apps and `Depends`.
- Call this v1.0; it is too small, and v1.0 scope stays open as decision-20.
<!-- SECTION:ALTERNATIVES:END -->
