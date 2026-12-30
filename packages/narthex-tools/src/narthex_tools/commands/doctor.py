"""``narthex doctor``: environment health, or the environment and one target."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort  # noqa: TC001  # get_toolchain is a reflected dependency
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP

group: CommandGroup[Any] = CommandGroup("doctor")

#: What a run needs that this package does not install for it.
DOCTOR_CHECKS = (
    ("python", "the interpreter the toolchain runs on"),
    ("narthex", "this tool"),
    ("jinja2", "rendering clients, the scaffold and the help"),
    ("rich", "the console the toolchain prints to"),
)


@group.cmd("doctor")
def handle_doctor(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str | None = Option(None, help="Also inspect an app: module:attribute, a module with one App, or a project directory"),
    path: str = Option(".", help=PATH_HELP),
) -> None:
    """Say what the toolchain found: the interpreter, this tool, and the packages some commands need.

    A missing optional package is not a failure of the tool: the library runs
    without it. ``doctor`` says what is missing and which extra installs it, so
    that the answer is in one place instead of in a traceback. With ``--target``
    it also reports the app target, settings model, and local config-file presence;
    those project diagnostics do not turn environment health into a project gate.
    """
    import importlib
    import sys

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
    if target is not None:
        target_records = toolchain.target_diagnostics(target, path=ctx.cwd / path)
        records.extend(target_records)
        rows.extend((item["check"], item["found"], item["what"]) for item in target_records)
    if ctx.json:
        ctx.output(records)
    else:
        ctx.output(rows, columns=("check", "found", "what"), shape=None)
    if failed:
        raise SystemExit(1)


def _extra_for(name: str) -> str:
    """The runtime extra that provides a missing package."""
    return {"jinja2": "templates", "rich": "rich", "mcp": "agents"}.get(name, "all")
