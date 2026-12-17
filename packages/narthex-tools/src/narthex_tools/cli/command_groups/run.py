"""``narthex run``: one command of another app, in this process."""

from __future__ import annotations

from typing import Annotated, Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Argument, Option
from narthex.runtime.context import AppContext, get_host
from narthex.runtime.ports import Host
from narthex_tools.cli.contracts.ports import ToolchainPort
from narthex_tools.cli.services.toolchain import PATH_HELP, get_toolchain

group: CommandGroup[Any] = CommandGroup("run")


@group.cmd("run", mcp=False)
async def handle_run(
    ctx: AppContext[Any],
    target: Annotated[str, Argument()],
    toolchain: ToolchainPort = Depends(get_toolchain),
    host: Host = Depends(get_host),
    *,
    args: str | None = Option(None, help="The command line to run, as one string; the app's help by default"),
    path: str = Option(".", help=PATH_HELP),
) -> None:
    """Run one command of an app in this process, and exit with its code.

    ``narthex run mytool.cli:app --args "invoice list --state open"`` runs
    ``mytool invoice list --state open`` with the real terminal and the
    real environment. The arguments are one string, split the way a shell
    would split them.
    """
    code = await toolchain.run(target, args, path=ctx.cwd / path, host=host, env=ctx.env, cwd=ctx.cwd)
    raise SystemExit(code)
