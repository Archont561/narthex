"""The protocol of the agent service: what the root app and the built-in commands ask of it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, TextIO

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from ..app import App
    from ..core.declarations.group import CommandGroup
    from ..core.tree import Node
    from .mcp import McpServer


class AgentPort(Protocol):
    """What an app's agent surface answers: what it exposes, the skill document, the MCP server, its commands."""

    name: str | None
    expose: tuple[str, ...] | None

    def problems(self, node: Node) -> list[str]:
        """What stops the agent surface of the command tree ``node`` from being declared."""
        ...

    def skill(self, root: App[Any]) -> str:
        """The skill document of ``root``: what an agent reads about the app."""
        ...

    def server(self, root: App[Any], *, stderr: TextIO, env: Mapping[str, str], cwd: Path) -> McpServer:
        """An MCP server for the exposed commands of ``root``; its log goes to ``stderr``."""
        ...

    def group(self) -> CommandGroup[Any]:
        """The ``agents`` command group of the app."""
        ...
