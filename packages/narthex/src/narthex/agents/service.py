"""The agent service: what an app shows an agent, and the commands that serve it.

``App(agent=Agent(name="myapp"))`` gives an app an agent surface: the built-in
``<app> agents`` commands, whose handlers take the service as
``Depends(get_agent)``. The service owns everything it takes part in: which
commands are exposed, the skill document, the MCP server and its own command
group. What needs the MCP SDK or the template engine is imported when it is
used, so an app that never runs ``agents mcp`` or ``agents skill`` does not pay
for loading them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, TextIO

from ..core.errors import NarthexError
from ..runtime.context import AppContext  # noqa: TC001  # get_agent is a reflected dependency
from .exposure import agent_problems
from .ports import AgentPort  # noqa: TC001  # get_agent is a reflected dependency

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.declarations.group import CommandGroup
    from ..core.tree import Node
    from .mcp import McpServer


class Agent:
    """The agent surface of an app: the server name and, optionally, the top-level names to expose."""

    def __init__(self, *, name: str | None = None, expose: Sequence[str] | None = None) -> None:
        self.name = name
        self.expose = tuple(expose) if expose is not None else None

    def problems(self, node: Node) -> list[str]:
        """The declaration errors of the agent surface of the command tree ``node``."""
        return agent_problems(node, self)

    def skill(self, root: App[Any]) -> str:
        """The skill document: what an agent reads about the app."""
        from .skill import skill_document

        return skill_document(root, self)

    def server(self, root: App[Any], *, stderr: TextIO, env: Mapping[str, str], cwd: Path) -> McpServer:
        """An MCP server for the exposed commands of ``root``; its log goes to ``stderr``."""
        from .mcp import McpServer

        return McpServer(root, self, stderr=stderr, env=env, cwd=cwd)

    def group(self) -> CommandGroup[Any]:
        """The built-in ``<app> agents`` commands: the service's own command group."""
        # Registered by the app composition root.

        return command_group()


def get_agent(ctx: AppContext[Any]) -> AgentPort:
    """The agent service of the running app: what ``Depends(get_agent)`` provides."""
    agent = ctx.app.agent
    if agent is None:
        raise NarthexError("this app has no agent surface")
    return agent


def _missing_group() -> CommandGroup[Any]:
    raise RuntimeError("the built-in command group is not registered")


_group_factory = _missing_group


def register_group(factory: Callable[[], CommandGroup[Any]]) -> None:
    """Register the built-in command group with the composition root."""
    global _group_factory
    _group_factory = factory


def command_group() -> CommandGroup[Any]:
    """Return the registered built-in command group."""
    return _group_factory()
