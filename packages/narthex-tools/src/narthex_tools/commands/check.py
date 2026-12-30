"""``narthex check``: what is wrong with an app, without running it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from narthex import CommandGroup
from narthex.core.codecs import codec
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

if TYPE_CHECKING:
    from narthex_tools.contracts.records import Report

group: CommandGroup[Any] = CommandGroup("check")


@group.cmd("check")
def handle_check(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
) -> None:
    """Check an app and its project: declarations, documentation, settings and required layout. Exits 1 when something is wrong.

    Nothing is run: the app is imported and resolved the way the engine
    resolves it, and the linter reads what it declares. Project layout and
    settings declarations are checked as well. A problem is listed with the
    command path, and the line, it was found at.
    """
    report: Report = toolchain.check(target, path=ctx.cwd / path)
    # The JSON API exposes a JSON-ready record, while text output uses the
    # report renderer registered by the composition root.
    ctx.output(codec.json_of(report) if ctx.json else report)
    if not report.ok:
        raise SystemExit(1)
