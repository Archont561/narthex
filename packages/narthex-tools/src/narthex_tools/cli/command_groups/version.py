"""``narthex version``: the installed version of narthex."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex_tools.cli.contracts.ports import ToolchainPort
from narthex_tools.cli.services.toolchain import get_toolchain

group: CommandGroup[Any] = CommandGroup("version")


@group.cmd("version")
def handle_version(toolchain: ToolchainPort = Depends(get_toolchain)) -> str:
    """The installed version of narthex."""
    return toolchain.version()
