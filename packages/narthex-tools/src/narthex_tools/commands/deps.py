"""``narthex deps``: what each command asks for, and whether it is cached."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("deps")


@group.cmd("deps")
def handle_deps(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    why: str | None = Option(None, help="Show only the commands that ask for this dependency"),
) -> None:
    """Print the dependency graph of an app: what each command asks for, and whether it is cached.

    ``--why NAME`` narrows it to the commands that ask for ``NAME``, which is the
    question a scope bug actually poses: not "what does this command need" but
    "who is building this".
    """
    records = toolchain.dependencies(target, path=ctx.cwd / path)
    if why is not None:
        records = [record for record in records if record["name"] == why]
    ctx.output(records, columns=("command", "name", "returns", "cached", "file"), shape=None)
