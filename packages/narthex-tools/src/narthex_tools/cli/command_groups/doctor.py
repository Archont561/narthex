"""``narthex doctor``: the interpreter, this tool, and the packages some commands need."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.runtime.context import AppContext

group: CommandGroup[Any] = CommandGroup("doctor")

#: What a run needs that this package does not install for it.
DOCTOR_CHECKS = (
    ("python", "the interpreter the toolchain runs on"),
    ("narthex", "this tool"),
    ("jinja2", "rendering clients, the scaffold and the help"),
    ("rich", "the console the toolchain prints to"),
)


@group.cmd("doctor")
def handle_doctor(ctx: AppContext[Any]) -> None:
    """Say what the toolchain found: the interpreter, this tool, and the packages some commands need.

    A missing optional package is not a failure of the tool: the library runs
    without it. ``doctor`` says what is missing and which extra installs it, so
    that the answer is in one place instead of in a traceback.
    """
    import importlib
    import sys

    from narthex_tools.cli.services.toolchain import toolchain

    rows: list[tuple[str, ...]] = []
    failed = False
    records: list[dict[str, Any]] = []
    for name, what in DOCTOR_CHECKS:
        if name == "python":
            found, where = sys.version.split()[0], sys.executable
        elif name == "narthex":
            found, where = toolchain.version(), "narthex"
        else:
            try:
                module = importlib.import_module(name)
            except ImportError:
                found, where = "missing", f"pip install narthex[{_extra_for(name)}]"
            else:
                found, where = getattr(module, "__version__", "installed"), what
        rows.append((name, found, where))
        records.append({"check": name, "found": found, "what": where})
        if name == "narthex" and found.startswith("0.0.0"):
            failed = True
    if ctx.json:
        ctx.output(records)
    else:
        ctx.output(rows, columns=("check", "found", "what"), shape=None)
    if failed:
        raise SystemExit(1)


def _extra_for(name: str) -> str:
    """The runtime extra that provides a missing package."""
    return {"jinja2": "templates", "rich": "rich", "mcp": "agents"}.get(name, "all")
