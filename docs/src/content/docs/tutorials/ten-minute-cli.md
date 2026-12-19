---
title: Build a CLI in about ten minutes
description: Build a useful command-line app from an empty directory.
---

# Build a CLI in about ten minutes

`todobox` is a to-do list that lives in one JSON file, built from an empty directory.
Every command in this document was run to write it; every output shown is the real one.

You need Python 3.11 or newer. The `narthex-tools` distribution provides the developer command and depends on the `narthex` runtime, so one install gives you both:

```console
$ python -m pip install narthex-tools
```

From this repository, install both distributions in editable mode with
`python -m pip install -e packages/narthex -e packages/narthex-tools`. This lets the CLI and generated app use the checkout versions.

## 1. Start from a scaffold (1 minute)

```console
$ narthex new todobox
wrote 7 files under ./todobox
  cd todobox && pip install -e .
  todobox hello --name Ada
```

```console
$ cd todobox && ./todobox hello --name Ada
Hello, Ada!
```

Seven files, and the one that matters is `src/todobox/cli.py`:

```python
from narthex import App, AppContext, Option

app = App("todobox", help="Say what this tool does in one line.")


@app.cmd
def hello(ctx: AppContext, *, name: str = Option("world", help="Who to greet")) -> str:
    """Say hello."""
    return f"Hello, {name}!"


def main() -> None:
    """Run the command line."""
    app.run()
```

Three things are already true, and they stay true for everything you add:

- **The function is the command.** Its name is the command's name, its docstring is
  the help line, and its `Option()`s are the flags.
- **The help comes from the declarations**, so it cannot drift from the parser.
- **`return` is output.** A returned string is what the command prints.

`narthex check` reads the app the way a person would, and is worth running as you go:

```console
$ narthex check --target todobox.cli:app
todobox: ok, 9 command(s), 14 input(s)
```

Nine, for two commands: the scaffold mounts `shell` (and `config`, once there are
settings), which are real commands that need checking like any other.

## 2. A real command, with a real file (3 minutes)

Replace `cli.py` with this. It is the whole store — two functions — and two commands:

```python
"""todobox: a to-do list that lives in one file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from narthex import App, AppContext, Argument, Option

app = App("todobox", help="A to-do list that lives in one file.")

#: Where the list lives, unless --file or TODOBOX_FILE says otherwise.
DEFAULT_FILE = Path("todo.json")


def read(path: Path) -> list[dict[str, Any]]:
    """The list in ``path``; an empty one when the file is not there yet."""
    if not path.exists():
        return []
    return list(json.loads(path.read_text()))


def write(path: Path, items: list[dict[str, Any]]) -> None:
    """Put ``items`` in ``path``, in the order they were given."""
    path.write_text(json.dumps(items, indent=2) + "\n")


@app.cmd
def add(
    ctx: AppContext[Any],
    title: str = Argument(help="What there is to do."),
    *,
    path: Path = Option(DEFAULT_FILE, env="TODOBOX_FILE", help="The file to write."),
) -> dict[str, Any]:
    """Add one thing to the list."""
    items = read(path)
    items.append({"id": len(items) + 1, "title": title, "done": False})
    write(path, items)
    return items[-1]


@app.cmd
def list_tasks(
    *,
    path: Path = Option(DEFAULT_FILE, env="TODOBOX_FILE", help="The file to read."),
) -> list[dict[str, Any]]:
    """Show everything on the list."""
    return read(path)


def main() -> None:
    """Run the command line: the entry point the scaffold's packaging calls."""
    app.run()
```

`main` stays: the scaffold's `pyproject.toml` names it as the console script, so every
version of `cli.py` in this tutorial ends with it.

```console
$ todobox add "buy milk" | cat
id	1
title	buy milk
done	false

$ todobox add "walk the dog" | cat
id	2
title	walk the dog
done	false

$ todobox list-tasks | cat
id	title	done
1	buy milk	false
2	walk the dog	false
```

At a terminal, a single record is laid out as fields and a list is drawn as a table.
In a pipe, a record becomes `key<TAB>value` lines and a list of records is TSV with
a header. The `| cat` above makes that pipe format explicit; it is stable and is the
same format the `cut` command below reads.

What to notice:

- **`Argument` versus `Option`** is the whole of the split: `title` is typed by
  position (`todobox add "buy milk"`), `path` is typed after a flag
  (`--path list.json`). Declaring a positional as `Option()` is a startup error that
  names `Argument`, and the other way round — the mistake cannot reach a user.
- **`env="TODOBOX_FILE"`** makes the flag optional: the value comes from the command
  line, else that variable, else the default.
- **`Path` and `int` just work.** The annotation is converted, so `done 2` takes a
  number and `--path x` a path, without `argparse` in sight.
- **`list_tasks` becomes `list-tasks`** — and the builtin `list` is left alone.
- **Returning a `dict`** gives a person labeled fields at a terminal and `key<TAB>value`
  lines to a pipe. Returning a *list* draws a table for a person and TSV with a header
  for a pipe:

```console
$ todobox list-tasks | cut -f2
title
buy milk
walk the dog
```

`cut` works because a record is one line when piped. `--table` asks for a drawn box
across a pipe anyway, and `--json` is a different question with a different answer.

## 3. Failure that a script can read (2 minutes)

Use typed errors to make a failure script-readable. The `done` command starts here:

```python
from narthex import App, AppContext, Argument, NotFound, Option, UsageError


@app.cmd
def done(
    item: int = Argument(help="The id of the item to tick off."),
    *,
    path: Path = Option(DEFAULT_FILE, env="TODOBOX_FILE", help="The file to change."),
) -> dict[str, Any]:
    """Tick one item off."""
    items = read(path)
    for row in items:
        if row["id"] == item:
            row["done"] = True
            write(path, items)
            return row
    raise NotFound(
        f"there is no item {item}",
        hint="`todobox list-tasks` shows what there is",
    )
```

```console
$ todobox done 1 | cat
id	1
title	buy milk
done	true

$ todobox done 9
todobox:
├── error: there is no item 9
└── hint: `todobox list-tasks` shows what there is
$ echo $?
4
```

That `4` is the promise. Each error has a code, so a shell script branches on what
happened instead of reading English:

| Error | Code | Means |
|---|---|---|
| `UsageError` | 2 | the line was wrong |
| `Refused` | 3 | the framework declined |
| `NotFound` | 4 | the thing named is not there |
| `Conflict` | 5 | the request contradicts the state |

Anything else is a bug in the app: exit 1, and `--debug` adds the traceback.

## 4. A dry run, for free (2 minutes)

`add` writes a file. Giving the command the plan and putting the write inside
`with plan:` makes `--dry-run` work with no extra machinery — `ctx.dry_run()`
opens the same block and is kept as an alias:

```python
@app.cmd
def add(
    ctx: AppContext[Any],
    plan: Plan,
    title: str = Argument(help="What there is to do."),
    *,
    path: Path = Option(DEFAULT_FILE, env="TODOBOX_FILE", help="The file to write."),
) -> dict[str, Any]:
    """Add one thing to the list."""
    items = read(path)
    items.append({"id": len(items) + 1, "title": title, "done": False})

    with plan:

        def save(path: Path, items: list[dict[str, Any]]) -> None:
            write(path, items)

        plan.step(f"write {len(items)} item(s) to {path}", save, path, items)
    return None if ctx.dry else items[-1]
```

```console
$ todobox --dry-run add "third thing"
would write 3 item(s) to todo.json
$ todobox list-tasks | cat
id	title	done
1	buy milk	true
2	walk the dog	false
```

The step's *body* never ran — `save` is the function that was not called — and the
text was filled in from the call's arguments. That is the whole mechanism: **the
same code path, with the writing taken out.**

`return None if ctx.dry else ...` is there because a dry run should not also report a
record it did not create.

## 5. A dependency, for the list (1 minute)

Something a command needs that is not a user input — a store, a client — is a
`Depends`. The file location is shared app configuration, so resolve it from the
invocation rather than reading a process-global environment variable. Add `Depends`
to the imports, place the provider before the new command, and keep both above
`main()` at the bottom of `cli.py`:

```python
from narthex import Depends

def get_store(ctx: AppContext[Any]) -> Path:
    """The list file selected for this invocation."""
    selected = Path(ctx.env.get("TODOBOX_FILE", str(DEFAULT_FILE)))
    return selected if selected.is_absolute() else ctx.cwd / selected

@app.cmd
def count(store: Path = Depends(get_store)) -> dict[str, int]:
    """How many things are on the list."""
    return {"items": len(read(store))}
```

`ctx.env` and `ctx.cwd` are the environment and working directory of this run, so
`count` reads the same `TODOBOX_FILE` or `todo.json` used by `add` and `list-tasks`.
Narthex calls `get_store` once per invocation and caches its result by default.

```console
$ todobox count | cat
items	2
```

A test can replace the provider without patching the environment or touching the
real list:

```python
from narthex.testing import run
from todobox.cli import app, get_store


def test_count_with_a_fake_store(tmp_path):
    filename = tmp_path / "list.json"
    filename.write_text('[{"id": 1, "title": "buy milk", "done": false}]')
    result = run(app, "count", replace={get_store: lambda: filename})
    assert result.record == {"items": 1}
```

For an argv-specific `--path`, keep the path as an `Option`; dependencies provide
resources and context, not other handler inputs.

## 6. Your own text view (1 minute)

The table above is the built-in. To choose the columns, declare a renderer for the
shape — the row type, `dict` here:

```python
@app.renderer(dict)
def one_row(ctx: AppContext[Any], value: dict[str, Any]) -> str:
    """One item, as one line."""
    return f"{value['id']:<3} {'x' if value['done'] else ' '} {value['title']}"
```

```console
$ todobox list-tasks
1   x buy milk
2     walk the dog
```

A renderer receives the context first, then the value, and returns the text. It is
asked **once per record**, so a list gets one line each — and `add`'s single record
now prints the same way, which is usually what you want and is worth knowing before
it surprises you. It is used on a pipe too: a shape's own renderer is its author's
decision, and wins over the tab-separated default.

Instead of building the text in the renderer function, have it call
`ctx.render_template`. Install Jinja2 with `pip install 'narthex[templates]'`,
set the app's `templates=` directory, and add `templates/item.txt.j2`:

```jinja2
{{ "%-3s %s %s"|format(value["id"], "x" if value["done"] else " ", value["title"]) }}
```

```python
app = App("todobox", help="A to-do list that lives in one file.", templates="templates")

@app.renderer(dict)
def one_row(ctx: AppContext[Any], value: dict[str, Any]) -> str:
    """Render one record from a template."""
    return ctx.render_template("item.txt.j2", value=value)
```

## 7. A secret, in three lines (30 seconds)

A token is not a `str`. Annotate it `Secret[str]` and give it an `env=`:

```python
from narthex import Secret

@app.cmd
def sync(*, token: Secret[str] = Option(..., env="TODOBOX_TOKEN")) -> dict[str, str]:
    """Say whether there is a token, without ever showing it."""
    return {"token": token}          # prints as ********
```

```console
$ TODOBOX_TOKEN=s3cret todobox sync | cat
token	********
```

It prints as `********`, never reaches a record and never appears in an error, and
`.expose()` is the one way to get the `str` out — so the line where it is used is a
line that says so. A secret typed on the command line is refused: it would be in your
shell's history.

## 8. A test, in ten lines (1 minute)

Every command above is a function, so a test is a command line:

```python
"""tests/test_cli.py"""

from narthex.testing import run
from todobox.cli import app


def test_add_then_list(tmp_path):
    where = {"TODOBOX_FILE": str(tmp_path / "list.json")}
    assert run(app, "add", "buy milk", env=where).record["title"] == "buy milk"
    # one record, and it is the list: the command returned a list, not its items
    assert run(app, "list-tasks", env=where).record == [{"id": 1, "title": "buy milk", "done": False}]
    assert run(app, "count", env=where).record == {"items": 1}


def test_missing_item_exits_4(tmp_path):
    result = run(app, "done", "9", env={"TODOBOX_FILE": str(tmp_path / "list.json")})
    assert result.code == 4
    assert "there is no item 9" in result.err
```

`run` takes the same words a shell would, and gives back the exit code, the records,
stdout and stderr. `env={}` is **empty by default**, so your own environment does not
leak into a test; `tty=False` asks for the pipe form. `.record` is the one record and
raises if there are more; `.records` is all of them, and a command that returns a list
returns it as *one* record — `[[]]` is "a list, and it is empty".

## 9. Where to go next

In a repository checkout, the runnable examples live at the workspace root; run
both suites with `pixi run --locked -e py crossgrain run examples:test`.

- **`examples/invoices/`** — nine commands over one data shape: hooks, a secret,
  templates, a sub-app.
- **`examples/wrapper/`** — a thin skin over another command line: argument
  passthrough, the tool's exit status, its streams.
- **`doc-20 - The-public-API.md`** — the 29 names that are promised.
- **`doc-18 - The-argv-grammar.md`** — exactly how a line is read.

The one rule that explains most of the framework: **declare the shape, and the
parser, the help, the JSON, the completion and the IR are all derived from it.**
When two of those disagree, it is a bug in the framework, not a thing to fix twice.
