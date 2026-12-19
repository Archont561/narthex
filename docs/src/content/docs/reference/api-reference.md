---
title: The API reference
description: Every public Narthex name, with runnable Python examples.
---

# The API reference

Every name in [`doc-20 - The-public-API.md`](https://github.com/Archont561/narthex/blob/main/backlog/docs/doc-20%20-%20The-public-API.md),
with an example. Import from `narthex`; `from narthex.testing import run` for tests.
Anything not here is internal and may move.

- [App](#app) · [Commands](#commands) · [Inputs](#inputs) · [Context](#context)
- [Settings](#settings) · [Agent](#agent) · [Shell](#shell) · [Hooks](#hooks)
- [Errors](#errors) · [Secret](#secret) · [converter](#converter) · [codec](#codec)
- [Origin](#origin) · [Outcome](#outcome) · [Secret and Field](#field) · [testing](#testing)

Every snippet below is a real program that was run; outputs are the real ones.

---

## App

`App(name, *, version="", help="", ctx=None, settings=None, agent=None, shell=None, mcp=None, templates=(), output=None, help_template=None)`

The root of the tree. `ctx=` names the class a handler's `ctx` is annotated with
(default `AppContext`); `settings=`, `agent=` and `shell=` attach the three services;
`templates=` sets where `ctx.render_template(name, **values)` looks for Jinja2
files. Renderer registration is function-only: a renderer may return custom text or
delegate to a template through the context. `output=` replaces the text layout port.
`version=` is what `--version` prints; without it, `--version` says `NAME unknown`.

```python
from narthex import App, AppContext, Option

app = App("hello", help="Say hello.")

@app.cmd
def hello(ctx: AppContext, *, name: str = Option("world", help="Who to greet")) -> str:
    """Say hello."""
    return f"Hello, {name}!"

def main() -> None:
    app.run()
```

```console
$ hello --name Ada
Hello, Ada!
```

| Method | What it does |
|---|---|
| `@app.cmd` | declare a command; `@app.cmd("other-name")` renames it |
| `app.include(group, name=..., flatten=True)` | mount a sub-app, or splice a namespace group's contents into its parent |
| `@app.renderer(Shape)` | register a function as the text view of one record |
| `@app.before` / `@app.after` | a hook around every command |
| `app.run(argv=None)` | the command line: parses `sys.argv`, writes, exits |
| `--version` | `NAME VERSION` from `App(..., version=...)`, answered before anything is constructed |
| `app.invoke(argv, *, stdout=, stderr=, stdin=, env=, cwd=, interactive=, tty=)` | run one line in-process; returns `(code, records)` |
| `app.dependency_overrides[dependency] = factory` | replace a `Depends` for a test |
| `app.document()` / `app.ir()` | the IR as data: every command, input, hook and renderer; `document()` reports problems instead of raising |

## Commands

`@app.cmd` on a function. The function *is* the declaration:

- the **name** is the command word, with underscores as dashes (`list_tasks` →
  `list-tasks`; a name that would shadow the builtin `list` is left alone because the
  word becomes `list-tasks`);
- the **docstring** is the help line;
- the **signature** is the inputs, split by annotation and by keyword-only;
- the **return value** is the output: text, a dict (`key value` lines), a list (a table,
  or TSV on a pipe), a dataclass (its fields), or `None` (nothing).

```python
@app.cmd
def add(title: str = Argument(help="What there is to do.")) -> dict[str, str]:
    """Add one thing."""
    return {"added": title}
```

A handler may also be `async def`, and may **yield**: one record per `yield`
(streaming).

`CommandGroup(name, *, help="", mcp=None, builtin=False)` is the same thing as an app,
for the commands that belong together:

```python
from narthex import App, CommandGroup

app: App[object] = App("demo")  # bound below, so that `include` has an app to go on
admin: CommandGroup[object] = CommandGroup("admin", help="Maintenance.")

@admin.cmd
def prune(days: int = 30) -> dict[str, int]:
    """Prune old rows."""
    return {"pruned": days}

app: App = App("demo")
app.include(admin)
```

```console
$ demo admin prune --days 7
pruned  7
```

Use `flatten=True` instead of the usual include when a group is only a namespace
and its commands should appear beside the parent's commands:

```python
app.include(admin, flatten=True)
```

That makes the command `demo prune`, not `demo admin prune`, and removes the
`admin` node from both the built tree and IR. Child groups stay named unless
their own mounts also use `flatten=True`. A flattened group must be a plain
`CommandGroup` with no own command, hooks, renderers, or MCP visibility policy;
otherwise tree construction fails at startup. Flattening drops the group's
`help` text. Flattened command and sub-app name collisions also fail at startup,
with both declarations identified in the error. `name=` has no effect when `flatten=True`.

## Inputs

Three declarations, one rule: **`Argument` is typed by position, `Option` is typed
after a flag, `Field` lives in a settings model.** Getting it wrong is a startup
error that names the other one — checked when the app is first run (and by
`narthex check`), not when the function is decorated, because a decorator cannot see
the whole app.

```python
Argument(default=UNSET, *, env=None, prompt=None, help=None, secret=False,
         convert=None, validate=None, default_factory=None, complete=None)
Option(  default=UNSET, *, env=None, prompt=None, help=None, secret=False,
         convert=None, validate=None, default_factory=None, complete=None)
Field(   default=UNSET, *,           prompt=None, help=None, secret=False,
         convert=None, validate=None, default_factory=None, complete=None)
```

| Form | Meaning |
|---|---|
| `n: int = Argument()` | a required positional |
| `n: int = Argument(3)` | a positional with a default — **an error**: a default would make it optional, and optional positionals are what `--n` is for. The app still builds; the first run refuses it: `Argument(...) declares a value typed by position, but 'n' would be --n: use Option` |
| `--name str = Option("x")` (keyword-only) | an optional flag with a default |
| `--tag str = Option(...)` on `list[str]` | repeatable: one value per occurrence, `--tag a --tag b` → `["a", "b"]` |
| `args: list[str] = Argument(), /` | **the rest of the line**: zero or more words, in order, never required |
| `path: Path = Option(...)` | any annotated type the converter knows: `int`, `float`, `bool`, `Decimal`, `Path`, `date`, `datetime`, `time`, enums, `Literal`; a type of your own gets a conversion with `@converter(...)` |
| `token: str = Option(..., env="MYAPP_TOKEN")` | argv, else the variable, else the default |
| `name: str = Option(..., prompt="Name?")` | asked on a terminal when missing |
| `password: Secret[str] = Option(..., env="...")` | masked, never in a record or an error |
| `n: int = Option(..., validate=positive)` | checked after conversion; the function raises `ValueError` to refuse |
| `n: int = Option(..., convert=int)` | a one-off conversion, instead of the annotation |
| `name: str = Option(..., complete=names)` | completion candidates for `shell` |

```console
$ demo add "buy milk" --tag home --tag urgent
added  buy milk
```

A `bool` option is a switch and is *negatable*: `--force/--no-force`. Every option has
a `--no-` spelling whether or not you ask for it, so `--no-quiet` works for a
`quiet: bool = Option(False)`.

## Depends

`Depends(fn, *, use_cache=True)` calls `fn` (once per invocation, by default) and passes
the result. `fn` may be a class as well: it is constructed from its `__init__`, which
takes the context and other dependencies the same way. The replacement point for a test
is `app.dependency_overrides`.

```python
from narthex import App, Depends

def get_tool() -> str:
    """Which tool to talk to."""
    return "docker"

app = App("demo")

@app.cmd
def which(tool: str = Depends(get_tool)) -> dict[str, str]:
    """Which tool."""
    return {"tool": tool}
```

```python
app.dependency_overrides[get_tool] = lambda: "podman"
```

A dependency may also be a class — a service whose `__init__` takes the context and
other dependencies, constructed once per invocation:

```python
class Picker:
    """The tool picker: one per invocation."""

    def __init__(self, tool: str = Depends(get_tool)) -> None:
        self.tool = tool

@app.cmd
def pick(picker: Picker = Depends(Picker)) -> dict[str, str]:
    """Which tool, as a service."""
    return {"tool": picker.tool}
```

The framework provides four, each of which is just a function:

```python
from narthex import get_agent, get_host, get_settings, get_shell

@app.cmd
def services(
    settings: object = Depends(get_settings),
    agent: object = Depends(get_agent),
    shell: object = Depends(get_shell),
    host: object = Depends(get_host),
) -> dict[str, str]:
    """The four services this invocation has."""
    return {"settings": type(settings).__name__, "agent": type(agent).__name__,
            "shell": type(shell).__name__, "host": type(host).__name__}
```

`get_settings` is the settings service (`Settings(...)`), `get_agent` the agent service
(`Agent(...)`), `get_shell` the shell service (`Shell()`), and `get_host` the
invocation's host -- its streams, its width, whether it may draw. A command that needs
the terminal itself asks for the host rather than reaching into the engine, which is
what `examples/wrapper/` does.

## Context

`AppContext` — annotate a handler's `ctx` with it (`ctx: AppContext`, or
`AppContext[MySettings]` when the app has settings). The promised methods:

| Call | Gives |
|---|---|
| `ctx.output(value)` | write one record, rendered for a human, or JSON under `--json` |
| `ctx.render(value)` | the text `value` *would* be printed as |
| `ctx.render_template(name, value=, **context)` | a Jinja2 template rendered for a renderer function, with `value`, `ctx`, `out` and extra context |
| `ctx.table(cols, rows, title=, caption=)` | a table as text, laid out for this terminal |
| `ctx.tree(value)` | a nested mapping as a tree |
| `ctx.style(text, bold=, color=, dim=, italic=, underline=)` | styled text, plain when colour is off |
| `ctx.console.print(...)` | a line for a human — **on stderr**, so a pipe does not see it |
| `ctx.progress(label, total=)` | a progress line on stderr; a context manager |
| `ctx.ask(msg, default=, secret=)` / `ctx.pick(...)` / `ctx.confirm(msg)` | ask, choose, confirm |
| `ctx.dry_run()` | the alias of `with plan:`: a `with` block whose `plan.step(...)` bodies do not run under `--dry-run` |
| `ctx.app`, `.command`, `.argv`, `.env`, `.cwd` | where this invocation is |
| `ctx.settings` | the settings model |
| `ctx.dry`, `.json`, `.width`, `.color`, `.clock`, `.cancelled` | what this run is |
| `ctx.overrides` | `--set` values, as a mapping |
| `ctx.origins`, `ctx.origin(name)` | where each input's value came from — with no value in it |

```python
@app.cmd
def report(ctx: AppContext) -> None:
    """A small table, written by hand."""
    ctx.output({"name": "Ada", "lines": 1200})
    if not ctx.json:
        ctx.console.print(f"({ctx.width} columns)")
```

## Plan

`Plan` — annotate a handler's `plan` with it (`plan: Plan`), the same way as
`ctx`. The invocation's plan arrives by annotation; `with plan:` opens the
region the steps belong to, and the outermost exit in a dry run emits the
steps. `ctx.dry_run()` opens the same block and is kept as an alias.

`plan.step(text, fn, *args)` runs `fn` and returns its result; in a dry run it
records `text` and returns `None` without calling `fn`, so the declaration is
the execution moment. `plan.astep(...)` awaits an `async def` body the same
way. The text is formatted where it is written — an f-string that names only
what the caller passed in, because a dry run has no result to name.

```python
@app.cmd
def add(title: str = Argument(), *, plan: Plan) -> None:
    """Append one item and write the file back."""
    items.append(title)
    with plan:

        def save(path: Path, items: list[str]) -> None:
            write(path, items)

        plan.step(f"write {len(items)} item(s) to {path}", save, path, items)
```

```console
$ demo --dry-run add "buy milk"
would write 1 item(s) to todo.json
$ demo --json --dry-run add "buy milk"
{"dry_run":true,"steps":["write 1 item(s) to todo.json"]}
```

## Settings

`Settings(model, *, global_path=None, file_format="toml")` — one dataclass, layered
from defaults, the global file, the local file, the environment (`MYAPP_<KEY>`) and
`--set key=value`. It becomes `ctx.settings`, and mounts the app's `config` commands.
`get_settings` is the same object as a dependency, for a command that wants the
service rather than the merged model.

```python
from dataclasses import dataclass

from narthex import App, AppContext, Field, Settings

@dataclass
class Config:
    path: str = Field("todo.json", help="The file the list lives in.")
    verbose: bool = Field(False, help="Say more.")

config = Settings(Config)
app: App = App("demo", settings=config)

@app.cmd
def where(ctx: AppContext[Config]) -> dict[str, object]:
    """Where the list lives."""
    return {"path": ctx.settings.path, "verbose": ctx.settings.verbose}
```

```console
$ demo where --set path=/tmp/list.json
path  /tmp/list.json
verbose  False
```

## Agent

`Agent(*, name=None, expose=None)` — serving the app to an agent over MCP
(`pip install narthex[agents]`). `expose=` limits which commands an agent sees, by
path. With it attached, `<app> agents` mounts the skill document and the MCP server.
`get_agent` is the dependency that hands a command the service, the same way
`get_settings` and `get_shell` do; a test replaces it with
`app.dependency_overrides[get_agent] = ...` rather than starting a server.

```python
from narthex import Agent, App

app: App = App("demo", agent=Agent(expose=["add", "list-tasks"]))
```

```console
$ demo agents skill          # the document an agent is given
$ demo agents mcp            # the MCP server, on stdio
```

An agent's tool call is one command: the same handler, the same records, no terminal.

## Shell

`Shell()` and `ShellKind` (`BASH`, `ZSH`, `FISH`, `POWERSHELL`). With a shell service
the app mounts `shell` (an interactive session) and `shell install` (the completion
scripts).

```python
from narthex import App, Shell, ShellKind

app: App = App("demo", shell=Shell())
shells = [kind.value for kind in ShellKind]      # ["bash", "zsh", "fish", "powershell"]
```

```console
$ demo shell install --shell zsh
$ demo shell                  # an interactive session over the same commands
```

`Option(complete=...)` supplies candidates; a `Path`-typed input completes files.

## Hooks

`@app.before` and `@app.after` run around every command. A hook takes `ctx`, and an
`after` hook takes an `Outcome`.

```python
from narthex import App, AppContext, Outcome

app: App = App("demo")

@app.before
def announce(ctx: AppContext) -> None:
    """Before the command."""
    ctx.console.print("starting")

@app.after
def report(ctx: AppContext, outcome: Outcome) -> None:
    """After it."""
    ctx.console.print(f"done: code {outcome.exit_code}, {len(outcome.records)} record(s)")
```

```console
$ demo add "buy milk" 2>&1 >/dev/null
starting
done: code 0, 1 record(s)
```

Both lines are on stderr, which is why a redirect is needed to see them on their own.

## Errors

Five, one base. Raise one and the engine prints it and exits with its code.

| Raise | Code | Printed as |
|---|---|---|
| `UsageError("...")` | 2 | the line was wrong |
| `Refused("...")` | 3 | the framework declined |
| `NotFound("...", hint="...")` | 4 | the thing is not there, and a hint |
| `Conflict("...")` | 5 | the request contradicts the state |
| `StartupError([...])` | 1 | the app does not build |
| `OutputError(...)` | 1 | writing the text raised |
| `NarthexError` | 1 | the base of all of them |

```python
from narthex import NotFound

raise NotFound("there is no item 9", hint="`demo list-tasks` shows what there is")
```

```console
$ demo done 9
demo:
├── error: there is no item 9
└── hint: `demo list-tasks` shows what there is
$ echo $?
4
```

`hint=` is the one extra thing: the line printed under the error. An `ImportError`
from a missing extra is already worded that way.

The other three, and the base, which `except` catches for all of them:

```python
from narthex import Conflict, NarthexError, OutputError, Refused, StartupError

raise Refused("a secret cannot be typed on the command line; give it env=")
raise Conflict("invoice #1 is paid, and cannot be edited")
raise UsageError("--times needs a number")

# the two an app rarely raises itself: the framework raises them when the app does
# not build, or when writing its output raised (a closed pipe is not the app's fault)
raise StartupError(["two commands are called list"])
raise OutputError("stdout is closed")

try:
    ...
except NarthexError as exc:
    # every error the framework raises is one of these, and carries .exit_code
    print(exc.exit_code)
```

## Secret

`Secret[T]` — a value that prints `********`, never reaches a record, and never appears
in an error. `.expose()` is the one way in, and saying it out loud at the call site is
the point.

```python
from narthex import Option, Secret

@app.cmd
def push(*, token: Secret[str] = Option(..., env="DEMO_TOKEN")) -> dict[str, str]:
    """Push with a token."""
    return {"token": token}          # prints as "********"
```

```console
$ DEMO_TOKEN=s3cret demo push
token  ********
```

Writing it as `.expose()` names the one moment the value becomes a `str`:

```python
requests.post(url, headers={"Authorization": f"Bearer {token.expose()}"})
```

A secret typed on the command line is refused — it would be in the shell's history and
in `ps`. Give it `env=` or a `prompt=`, and `narthex check` says so.

## converter

`@converter(type)` registers how a token becomes a type the framework does not know.
`first=True` asks it before the built-ins. It is tried when nothing else converts the
type, so a `datetime.date` need not be registered twice.

```python
from datetime import date

from narthex import converter

@converter(date)
def date_from_token(raw: str) -> date:
    """2026-01-02, and nothing else."""
    return date.fromisoformat(raw)
```

```console
$ demo when 2026-01-02
day  2026-01-02
```

`converter.schema(type)` is what the framework knows about a type — its kind, its
choices, its fields — and is what the JSON view and the help are built from.

## codec

`codec` is the text, JSON and config-file spelling of a value, for a type that needs
one. `@codec(Type)` declares the text form, `@codec.json(Type)` the JSON form,
`@codec.toml(Type)` the config-file form; `codec.text_of(value)` and
`codec.json_of(value)` ask.

```python
from dataclasses import dataclass

from narthex import codec

@dataclass(frozen=True)
class Money:
    cents: int

@codec(Money)
def money_text(value: Money) -> str:
    """Two decimal places, in text."""
    return f"{value.cents / 100:.2f}"

@codec.json(Money)
def money_json(value: Money) -> int:
    """Cents, in JSON."""
    return value.cents
```

```console
$ demo price
total  12.00
$ demo --json price
{"total":1200}
```

## Origin

`Origin(name, source, secret)` — where one input's value came from. `ctx.origins` is
the list in declaration order; `ctx.origin("name")` is one.

```python
@app.cmd
def where(ctx: AppContext, name: str = Argument(help="A name.")) -> list[dict[str, object]]:
    """Where each value came from."""
    return [{"input": o.name, "source": str(o.source), "secret": o.secret} for o in ctx.origins]
```

```python
run(app, "where", "hello").records   # [[{'input': 'name', 'source': 'token', 'secret': False}]]
```

No *value* is in an `Origin`: a record of provenance is not a record of secrets.

```python
from narthex import Origin

@app.cmd
def one(ctx: AppContext, name: str = Argument(help="A name.")) -> Origin:
    """Where the one input came from."""
    return ctx.origin("name")
```

`Origin` is not a record you usually return; it is a fact `ctx.origins` collects, and
`ctx.origin("name")` is the lookup. The class is exported so a type annotation can say
so.

## Outcome

`Outcome(exit_code, records, error)` — what an `@app.after` hook is given.

```python
from narthex import Outcome

@app.after
def report(ctx: AppContext, outcome: Outcome) -> None:
    """After it."""
    if outcome.error is not None:
        ctx.console.print(f"failed with {type(outcome.error).__name__}")
    else:
        ctx.console.print(f"{len(outcome.records)} record(s), code {outcome.exit_code}")
```

`Outcome` is a dataclass of `exit_code`, `records` and `error`, built after the handler
ran and before the `after` hooks are. It is also what a *test* of a hook builds, which
is why it is public: a hook that takes one can be called directly.

## Field

`Field` is `Option`'s spelling in a settings model: the same arguments, but the value
comes from a file or the environment rather than a flag.

```python
from dataclasses import dataclass

from narthex import Field

@dataclass
class Config:
    path: str = Field("todo.json", help="The file the list lives in.")
    token: str = Field("", secret=True, help="The sync token.")
```

A `Field` takes no `env=`: the settings service reads a variable for **every** field,
named from the app and the field — `Config.path` in an app called `demo` is
`DEMO_PATH`.

```console
$ demo where
path  todo.json
$ DEMO_PATH=/tmp/x.json demo where
path  /tmp/x.json
$ demo where --set path=/tmp/y.json
path  /tmp/y.json
```

## testing

`run(app, *argv, *, stdin="", env=None, interactive=False, cwd=".", width=None, replace=None, clock=None, tty=True)`

Runs one line in-process and gives back a `Result(code, records, out, err)`, with
`.record` for the single-record case.

```python
from narthex.testing import run
from todobox.cli import app

def test_add(tmp_path):
    result = run(app, "add", "buy milk", env={"TODOBOX_FILE": str(tmp_path / "l.json")})
    assert result.code == 0
    assert result.record["title"] == "buy milk"

def test_missing(tmp_path):
    result = run(app, "done", "9", env={"TODOBOX_FILE": str(tmp_path / "l.json")})
    assert result.code == 4
```

`env={}` is **empty by default**, so a developer's variables do not reach a test;
`tty=False` is a pipe, and then a record is tab-separated; `replace=` installs
dependency overrides for the run and puts them back.

## The `narthex` toolchain

The runtime framework and developer command are separate distributions. `narthex`
gives you the framework but not the developer `narthex` command. `narthex-tools`
depends on the runtime and the extras its scaffolds, client generators, and console
use, so installing it gives you both:

```console
$ pip install narthex-tools
```

### Commands that work

| Command | What it does |
|---|---|
| `narthex new NAME` | Write a project: package, one command, its tests, a pyproject |
| `narthex add PATH` | Write one command module into a project that exists |
| `narthex check [--target T]` | Lint an app: declarations, documentation and source |
| `narthex manifest [--check]` | Write, or verify, the IR manifest |
| `narthex ir` / `commands` | The IR document, or every command path |
| `narthex routes` | Every command, its flags, and where it is defined |
| `narthex deps [--why NAME]` | What each command depends on, and whether it is cached |
| `narthex docs [--out FILE]` | The Markdown reference, from the IR |
| `narthex explain -- LINE` | What a run of `LINE` would do, without doing it |
| `narthex run TARGET` | Run one command of another app, in this process |
| `narthex test [--args A]` | Run the project's own pytest suite |
| `narthex doctor` | What the toolchain found, and what to install if something is missing |
