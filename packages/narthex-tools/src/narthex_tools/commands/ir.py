"""``narthex ir``: what the serializer writes for an app."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("ir")


@group.cmd("ir")
def handle_ir(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    strict: bool = Option(False, help="Refuse a return type that is not a dataclass, TypedDict, NamedTuple, Enum or pydantic model"),
) -> str:
    """Print what the serializer writes for an app: every command, input, hook and renderer, as indented JSON."""
    return toolchain.ir(target, path=ctx.cwd / path, strict=strict)
