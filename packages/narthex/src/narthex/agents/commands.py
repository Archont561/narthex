"""The built-in ``<app> agents`` command group: ``mcp`` and ``skill``.

Both commands take what they need as a ``Depends``: the agent service and the
host of the invocation. Nothing here is ever exposed to agents.
"""

from __future__ import annotations

from typing import Any, TextIO

from ..core.declarations.depends import Depends
from ..core.declarations.group import CommandGroup
from ..core.errors import NarthexError
from ..runtime.context import AppContext, get_host
from ..runtime.ports import Host
from .ports import AgentPort
from .service import get_agent

AGENTS_HELP = "What an agent sees of this app: the skill document and the MCP server."


def _stdio(host: Host) -> tuple[TextIO, TextIO]:
    """The streams a server run by a command reads and writes."""
    streams = getattr(host, "streams", None)
    if streams is None:
        raise NarthexError("agents mcp needs the CLI host")
    stdin, stdout, _ = streams
    return stdin, stdout


def agents_group() -> CommandGroup[Any]:
    """The commands of ``<app> agents``: the agent service's own command group."""
    group: CommandGroup[Any] = CommandGroup("agents", help=AGENTS_HELP, mcp=False, builtin=True)

    @group.cmd
    async def mcp(ctx: AppContext[Any], agent: AgentPort = Depends(get_agent), host: Host = Depends(get_host)) -> None:
        """Serve the exposed commands as MCP tools over stdio."""
        stdin, stdout = _stdio(host)
        server = agent.server(ctx.app, stderr=host.stderr, env=ctx.env, cwd=ctx.cwd)
        await server.serve(stdin=stdin, stdout=stdout)

    @group.cmd
    def skill(ctx: AppContext[Any], agent: AgentPort = Depends(get_agent)) -> str:
        """Print the skill document: every exposed command, for an agent to read."""
        return agent.skill(ctx.app)

    return group
