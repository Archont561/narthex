"""``narthex commands``: every command path of an app."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex.runtime.context import AppContext
from narthex_tools.cli.contracts.ports import ToolchainPort
from narthex_tools.cli.services.toolchain import PATH_HELP, TARGET_HELP, get_toolchain

group: CommandGroup[Any] = CommandGroup("commands")


@group.cmd("commands")
def handle_commands(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
) -> list[str]:
    """List every command path of an app, one per line."""
    return toolchain.paths(target, path=ctx.cwd / path)
