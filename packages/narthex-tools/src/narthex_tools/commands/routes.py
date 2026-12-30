"""``narthex routes``: the resolved tree of an app."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("routes")


@group.cmd("routes")
def handle_routes(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
) -> None:
    """Print the resolved tree of an app: every command, the flags it takes, and where it is defined.

    The CLI half of what doc-15 calls a route. A command line has one address,
    which is its words, so there is no HTTP column until the HTTP surface
    exists; ``has_http`` is in the record and is false for every command.
    """
    ctx.output(toolchain.routes(target, path=ctx.cwd / path), columns=("command", "flags", "summary", "file"), shape=None)
