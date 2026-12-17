"""The MCP tool a command is offered as: its name, its description and the schema of its arguments.

Which commands are exposed is ``narthex.agents.exposure``; what an exposed one *looks
like* to an MCP client is here. ``tool_name`` and ``tool_definition`` are what
``tools/list`` answers with, and what the skill document lists.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..core.conversion import default_json, schema

if TYPE_CHECKING:
    from ..core.declarations.command import Input
    from ..core.tree import Node

DRY_RUN = {
    "type": "boolean",
    "description": "Run the command's plan steps without their bodies.",
}


def tool_name(node: Node) -> str:
    """The MCP tool name of a command: its path joined with underscores."""
    return "_".join(node.path)


def _schema(param: Input) -> dict[str, Any]:
    """The JSON Schema of one input; a field with its own converter takes a string, or an array of strings."""
    if param.convert is None:
        return schema(param.type)
    return {"type": "array", "items": {"type": "string"}} if param.repeatable else {"type": "string"}


def tool_definition(node: Node) -> dict[str, Any]:
    """``name``, ``description`` and ``inputSchema`` of one exposed command, as an MCP client is told about it."""
    command = node.command
    if command is None:
        raise ValueError("an MCP tool definition requires a command node")
    properties: dict[str, Any] = {}
    required: list[str] = []
    for param in command.inputs:
        fragment = _schema(param)
        if param.help:
            fragment = {**fragment, "description": param.help}
        if not param.required and param.default_factory is None:
            fragment = {**fragment, "default": default_json(param.type, param.default)}
        properties[param.name] = fragment
        if param.required:
            required.append(param.name)
    properties["dry_run"] = dict(DRY_RUN)
    description = "\n\n".join(part for part in (command.summary, command.description) if part)
    return {
        "name": tool_name(node),
        "description": description or tool_name(node),
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }
