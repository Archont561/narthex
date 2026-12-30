"""``narthex docs``: the command reference of an app, rendered from its IR."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import ToolchainPort
from narthex_tools.providers import get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("docs")


@group.cmd("docs")
def handle_docs(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    *,
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    out: str | None = Option(None, help="Write the reference here instead of to stdout"),
) -> None:
    """Write the Markdown reference of an app: every command, its inputs and where it is defined.

    The page is derived from the IR, never authored, so it cannot say something
    the code does not. ``--out`` writes it to a file -- ``docs/commands.md`` in a
    project is the usual place -- and stdout is the default so that a pipeline
    can pick it up.
    """
    text = toolchain.reference(target, path=ctx.cwd / path)
    if out is None:
        ctx.output(text, shape=None)
        return
    written = ctx.cwd / out
    written.parent.mkdir(parents=True, exist_ok=True)
    written.write_text(text, encoding="utf-8")
    ctx.console.print(f"wrote {written}")
