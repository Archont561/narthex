"""What the tests of the command line share: the sources of the projects they run against, and how a command line is run."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from typing import TYPE_CHECKING, Any

from tests.support import ROOT

from narthex_tools.app import app

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

GOLDEN = ROOT / "tests" / "golden"


CANONICAL_PACKAGE_FILES = (
    "__init__.py",
    "__main__.py",
    "app.py",
    "providers.py",
    "context.py",
    "settings.py",
    "commands/__init__.py",
    "contracts/__init__.py",
    "contracts/ports.py",
    "contracts/records.py",
    "domain/__init__.py",
    "services/__init__.py",
    "adapters/__init__.py",
)


def canonical_project(
    package: str,
    source: str,
    *,
    module: str = "app",
    src: bool = False,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """A loadable application with the complete canonical package tree."""
    base = f"src/{package}" if src else package
    files = {f"{base}/{name}": "" for name in CANONICAL_PACKAGE_FILES}
    files[f"{base}/{module}.py"] = source
    if extra:
        files.update(extra)
    return files


TOOL = '''\
"""A tool with a sub-app."""

from narthex import App

app = App("tool", help="A tool.")
invoice = App("invoice", help="Invoices.")
app.include(invoice)


@invoice.cmd
def list_invoices() -> list[str]:
    """List invoices."""
    return []
'''


#: A description that is one line in the document and far too long for a terminal:
#: eighty columns is where the wrap would land, so this is the case that used to break.
LONG_TEXT = (
    "Ship it to the target, and read this sentence as the thing that a terminal "
    "would have been asked to wrap: it is a hundred and some characters, it has "
    "no newline of its own, and it must come out of the manifest exactly as it is."
)

TOOL_LONG = f'''\
"""A tool whose one command is described at length."""

from typing import Literal

from narthex import App, Option

app = App("tool", help="A tool.")


@app.cmd
def deploy(*, target: Literal["dev", "prod"] = Option("dev", help="Where to deploy")) -> str:
    """Ship it.

    {LONG_TEXT}
    """
    return target
'''


#: A command appended to ``TOOL``: one the manifest ``TOOL`` describes has never heard of.
CHANGED = '''

@invoice.cmd
def audit() -> str:
    """Audit."""
    return "ok"
'''


TWO_ROOTS = '''\
"""Two apps that do not belong together."""

from narthex import App

one = App("one", help="One.")
two = App("two", help="Two.")
'''


DEMO_CLI = '''\
"""A tool behind a script entry point, in a src layout."""

from narthex import App

app = App("demo", help="A demo.")


@app.cmd
def hello() -> str:
    """Say hello."""
    return "hello"


def main() -> None:
    """Run the command line."""
    app.run()
'''


DEMO_PYPROJECT = """\
[project]
name = "demo"
version = "0.1.0"

[project.scripts]
demo = "demo.cli:main"
"""


NOISY = '''\
"""An app whose command does what a handler must not."""

from narthex import App

app = App("noisy", help="An app whose command does what a handler must not.")


@app.cmd
def loud(ctx: object) -> None:
    """Print straight to the process."""
    print("hello")
'''


UNDOCUMENTED = '''\
"""An app with gaps in its documentation."""

from narthex import App

app = App("undocumented", help="An app with gaps in its documentation.")


@app.cmd
def bare(x: int = 1) -> int:
    return x
'''


BROKEN = '''\
"""An app that does not build."""

from narthex import App, Depends

app = App("broken", help="An app that does not build.")


def needs_input(value: str) -> str:
    """A dependency that asks for an input, which a dependency cannot do."""
    return value


@app.cmd
def bad(value: str = Depends(needs_input)) -> str:
    """Take a dependency that is not declared the way a dependency must be."""
    return value
'''


def run(*argv: str, cwd: Path = ROOT, env: Mapping[str, str] | None = None) -> tuple[int, list[Any], str, str]:
    """Run one ``narthex`` command line in-process: ``(exit code, records, stdout, stderr)``.

    The environment is the process's, and ``env`` is laid over it. A test that
    asserts on a whole sentence wants ``COLUMNS`` wide: an error tree wraps to
    the width it is given, and the directory it names grows with pytest's
    ``tmp_path`` -- so the wrap would depend on how many tests ran first. A test
    that asserts on the wrap is the one that says what width it means.
    """
    out, err = io.StringIO(), io.StringIO()
    seen = {**os.environ, **(env or {})}
    code, records = app.invoke(list(argv), stdout=out, stderr=err, stdin=io.StringIO(), env=seen, cwd=cwd)
    return code, records, out.getvalue(), err.getvalue()


def python(*argv: str, cwd: Path, path: str) -> subprocess.CompletedProcess[str]:
    """Run ``python -m ...`` with ``path`` importable.

    The child dumps every thread's stack if it dies of a fatal error, so a
    failure that happened after the command answered still says which thread it
    happened on (task-93: the abort at interpreter shutdown).
    """
    env = {**os.environ, "PYTHONPATH": path, "PYTHONFAULTHANDLER": "1"}
    command = [sys.executable, "-m", *argv]
    options = {"cwd": cwd, "env": env, "capture_output": True, "text": True, "check": False, "timeout": 120, "shell": False}
    return subprocess.run(command, **options)  # noqa: S603


def script(source: str, *, cwd: Path, path: str) -> subprocess.CompletedProcess[str]:
    """Run ``source`` as a fresh interpreter's program with ``path`` importable."""
    env = {**os.environ, "PYTHONPATH": path, "PYTHONFAULTHANDLER": "1"}
    options = {"cwd": cwd, "env": env, "capture_output": True, "text": True, "check": False, "timeout": 120, "shell": False}
    return subprocess.run([sys.executable, "-c", source], **options)  # noqa: S603
