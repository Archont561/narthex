"""``narthex explain``: what a run would do, without doing it."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Argument, Option
from narthex.core.errors import NarthexError
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("explain")


@group.cmd("explain")
def handle_explain(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    line: list[str] = Argument(help="The command line to explain, as separate words"),
    /,
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
) -> None:
    """Say what a run would do: the command it reaches, the dependencies it builds, and the values it resolves.

    The line is resolved by the same walk the engine uses, so ``explain`` fails on
    a typo the way a run does, with the same sentence. Nothing is called: a
    dependency listed here is one that *would* be built, not one that was.
    """
    if not line:
        raise NarthexError("explain needs a command line", hint="narthex explain -- help")
    record = toolchain.explain(target, path=ctx.cwd / path, words=line)
    if ctx.json:
        ctx.output(record)
        return
    rows: list[tuple[str, ...]] = []
    values = record.get("values")
    for item in record["inputs"]:
        spelling = item["flag"] or item["name"]
        got = "—" if values is None else _cell(values.get(item["name"]))
        rows.append((spelling, item["type"] or "any", got))
    ctx.output(record["summary"] or " ".join(record["path"]), shape=None)
    ctx.output(rows, columns=["input", "type", "resolved"], shape=None)
    if record["depends"]:
        ctx.output("depends on " + ", ".join(record["depends"]), shape=None)


def _cell(value: Any) -> str:
    """One resolved value as a table cell."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    got = str(value)
    return got if got else '""'
