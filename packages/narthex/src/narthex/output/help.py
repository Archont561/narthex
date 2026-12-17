"""Help text: the Jinja2 template of the usage line and the sections under it, for one node of the tree.

The built-in template is ``output/help.txt.j2`` of the templates of the
framework. ``App(..., templates=...)`` is searched first, so a file of that
name in one of its directories is rendered instead, and
``App(..., help_template=...)`` names another template altogether. What a
template is rendered with is ``help_context``: plain data, every string of
it as it is, so a template is free to lay it out as it likes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..core.errors import NarthexError
from ..core.secret import redacted
from ..core.vocabulary import GLOBAL_HELP

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from ..core.declarations.command import Input
    from ..core.tree import Node

#: The template the help of an app is rendered with unless it names another.
HELP_TEMPLATE = "output/help.txt.j2"


def _metavar(param: Input) -> str:
    return param.name.replace("_", "-").upper()


def _input(param: Input) -> dict[str, Any]:
    """One input as a template is given it: its default is redacted when the input is a secret."""
    default = redacted(param.default)
    return {
        "name": param.name,
        "flag": param.flag or "",
        "metavar": _metavar(param),
        "positional": param.positional,
        "repeatable": param.repeatable,
        "negatable": param.negatable,
        "help": param.help or "",
        "choices": [str(choice) for choice in param.choices] if param.choices else [],
        "secret": param.secret,
        "variadic": param.variadic,
        # A variadic positional takes every word left on the line, so it may be
        # empty: it is not required, and it has no default to show either.
        "required": param.required and not param.variadic,
        "default": None if param.required or param.default_factory is not None or default is None else str(default),
    }


def help_context(node: Node) -> dict[str, Any]:
    """What a help template is rendered with for one node: its usage, what it does, and what is under it.

    ``usage`` is the usage line without its label, ``summary`` and
    ``description`` what the node's command says, ``app_help`` the help of the
    group when the node has no command of its own. ``commands`` and ``apps``
    are the rows under it, ``arguments`` and ``options`` the inputs of its
    command, ``globals`` the root flags. A string is as it was declared.
    """
    command = node.command
    usage = [" ".join(node.path)]
    if node.is_app:
        usage.append("[<command>]" if command is not None else "<command>")
    usage.append("[options]")
    if command is not None:
        usage.extend(_metavar(param) for param in command.positionals)
    return {
        "path": " ".join(node.path),
        "usage": " ".join(usage),
        "summary": command.summary if command is not None else "",
        "description": command.description if command is not None else "",
        "app_help": node.chain[-1].help if command is None else "",
        "commands": [{"name": name, "summary": child.summary} for name, child in node.commands.items()],
        "apps": [{"name": name, "summary": child.summary} for name, child in node.apps.items()],
        "arguments": [_input(param) for param in command.positionals] if command is not None else [],
        "options": [_input(param) for param in command.options] if command is not None else [],
        "globals": [{"flags": flags, "help": text} for flags, text in GLOBAL_HELP],
    }


def render_help(node: Node, *, templates: Iterable[Path] = (), template: str = HELP_TEMPLATE) -> str:
    """The help text of one node: its usage, what it does, and the commands, arguments and options under it.

    ``templates`` are the directories searched before the built-in ones, and
    ``template`` the template that is rendered. A template that cannot be found
    or rendered is a ``NarthexError`` that names it.
    """
    from ..extras import require
    from ..templating.environment import render

    TemplateError, TemplateNotFound = require("jinja2").TemplateError, require("jinja2").TemplateNotFound

    try:
        return render(template, overrides=templates, **help_context(node))
    except TemplateNotFound:
        raise NarthexError(
            f"the help template {template!r} was not found",
            hint="put it in a directory of App(..., templates=...), or name a built-in template",
        ) from None
    except TemplateError as exc:
        raise NarthexError(f"the help template {template!r}: {exc}") from None
