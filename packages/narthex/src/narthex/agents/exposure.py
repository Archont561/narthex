"""Which commands an agent may call.

Exposure: a command is exposed unless something nearer says otherwise. The
command's own ``mcp=`` wins, then the nearest group's (``mcp=False`` hides a
sub-app, ``@group.cmd(mcp=True)`` opts one back in), then the default, which
``Agent(expose=[...])`` narrows to the top-level names it lists. A built-in
command is never exposed.

What an exposed command looks like to an MCP client is ``narthex.agents.tool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .tool import tool_name

if TYPE_CHECKING:
    from collections.abc import Iterator

    from ..core.tree import Node
    from .ports import AgentPort


def walk(node: Node) -> Iterator[Node]:
    """The node and every node under it."""
    yield node
    for child in (*node.commands.values(), *node.apps.values()):
        yield from walk(child)


def exposed(node: Node, agent: AgentPort) -> bool:
    """True when an agent may call the command of ``node``."""
    command = node.command
    if command is None or command.builtin:
        return False
    if command.mcp is not None:
        return bool(command.mcp)
    for group in reversed(node.chain):
        if group.mcp is not None:
            return bool(group.mcp)
    if agent.expose is not None:
        path = list(node.path)
        return (path[1] if len(path) > 1 else path[0]) in agent.expose
    return True


def agent_problems(node: Node, agent: AgentPort) -> list[str]:
    """The declaration errors of the agent surface: a required secret input, or two tools with one name."""
    errors: list[str] = []
    names: set[str] = set()
    for child in walk(node):
        command = child.command
        if command is None or not exposed(child, agent):
            continue
        name = tool_name(child)
        if name in names:
            errors.append(f"agents mcp: two tools would be named {name!r}")
        names.add(name)
        for param in command.inputs:
            if param.secret and param.required:
                errors.append(
                    f"agents mcp: {' '.join(child.path)} needs the secret input {param.name!r} and cannot be exposed; "
                    "add mcp=False to the command or give the input a default"
                )
    return errors
