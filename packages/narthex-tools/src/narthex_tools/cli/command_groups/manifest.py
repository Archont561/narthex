"""``narthex manifest``: the IR of an app as one file, or the check that the file still matches."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex.core.errors import Conflict
from narthex.runtime.context import AppContext
from narthex_tools.cli.contracts.ports import ToolchainPort
from narthex_tools.cli.services.toolchain import PATH_HELP, TARGET_HELP, get_toolchain

group: CommandGroup[Any] = CommandGroup("manifest")


@group.cmd("manifest", mcp=False)
def handle_manifest(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain),
    *,
    check: bool = Option(False, help="Compare the file with the code instead of writing the manifest"),
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    strict: bool = Option(False, help="Refuse a return type that is not a dataclass, TypedDict, NamedTuple, Enum or pydantic model"),
) -> str | None:
    """The IR of an app as one file: every command, input, hook and renderer, in the order the IR builds it.

    ``narthex manifest > narthex.json`` writes the file that
    ``narthex check`` compares against the code. ``--check`` compares instead of
    writing: the manifest is stale when it differs from what the code builds,
    which is an error, not a warning (rule C001).
    """
    if check:
        stale = toolchain.drift(target, path=ctx.cwd / path)
        if stale is not None:
            raise Conflict(f"the manifest is stale: {stale}", hint="run narthex manifest to write it")
        return None
    return toolchain.manifest(target, path=ctx.cwd / path, strict=strict)
