"""The skill document: what an agent reads about the app.

The document is the Jinja2 template ``templates/Skill.md.j2`` in this
package. It is given the app's exposed commands with their inputs, the root
flags and the settings; everything about the layout is in the template. An app
that declares ``templates=...`` may replace it or extend
``narthex/agents/templates/Skill.md.j2``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..core.reflect import type_name
from ..core.vocabulary import GLOBAL_HELP
from .exposure import exposed, walk

if TYPE_CHECKING:
    from ..app import App
    from ..core.declarations.command import Command
    from .ports import AgentPort

TEMPLATE = "agents/templates/Skill.md.j2"


def _inputs(command: Command) -> list[dict[str, Any]]:
    """The inputs of one command as the template reads them."""
    return [
        {
            "name": param.name,
            "type": type_name(param.type),
            "required": param.required,
            "default": None if param.required or param.default_factory is not None else param.default,
            "choices": list(param.choices) if param.choices else None,
            "secret": param.secret,
            "help": param.help,
        }
        for param in command.inputs
    ]


def skill_document(root: App[Any], agent: AgentPort) -> str:
    """The skill document: what the app is, every exposed command with its inputs, the root flags and the settings."""
    from ..templating.environment import render

    commands: list[dict[str, Any]] = []
    for node in walk(root.tree()):
        command = node.command
        if command is None or not exposed(node, agent):
            continue
        commands.append(
            {
                "path": " ".join(node.path),
                "summary": command.summary,
                "description": command.description,
                "inputs": _inputs(command),
            }
        )
    settings = (
        [{"name": f.name, "type": type_name(f.type), "secret": f.secret, "help": f.help} for f in root.settings.declarations()]
        if root.settings is not None
        else []
    )
    return (
        render(
            TEMPLATE,
            overrides=root.templates,
            name=agent.name or root.name,
            description=root.help.split("\n", 1)[0] if root.help else agent.name or root.name,
            help=root.help,
            commands=commands,
            flags=GLOBAL_HELP,
            settings=settings,
        ).rstrip("\n")
        + "\n"
    )
