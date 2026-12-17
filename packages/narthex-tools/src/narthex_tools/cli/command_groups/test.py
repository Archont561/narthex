"""``narthex test``: run the project's own suite with pytest."""

from __future__ import annotations

import subprocess
import sys
from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.field import Option
from narthex.core.errors import Refused
from narthex.runtime.context import AppContext

group: CommandGroup[Any] = CommandGroup("test")


@group.cmd("test", mcp=False)
def handle_test(ctx: AppContext[Any], *, args: str | None = Option(None, help="Arguments to pass to pytest")) -> None:
    """Run the project's own suite with pytest, and exit with its code.

    ``narthex test`` is the project's tests, not narthex's. A project with no
    pytest installed is refused by name, with the line that installs it.
    """
    try:
        import importlib.util

        available = importlib.util.find_spec("pytest") is not None
    except (ImportError, ValueError):
        available = False
    if not available:
        raise Refused(
            "pytest is not installed, so there is no suite to run",
            hint="pip install pytest pytest-bdd",
        )
    pytest_args = [sys.executable, "-m", "pytest", *(args.split() if args else []), "-q"]
    code = subprocess.call(pytest_args, cwd=ctx.cwd, shell=False)  # noqa: S603
    if code != 0:
        raise SystemExit(code)
    ctx.console.print("the project's suite passed")
