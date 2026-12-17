"""The Jinja2 environment every narthex template is rendered with.

The built-in templates are data files of the packages that own them:

======================================  ==============================================
``shell/header.j2``                     the header every completion script starts with
``shell/bash.j2``, ``shell/zsh.j2`` …   one completion script per shell
``shell/readme.md.j2``                  the README of a directory of completion scripts
``agents/templates/Skill.md.j2``        the skill document an agent reads
``cli/scaffold/*.j2``                   the files ``narthex new`` writes, owned by ``narthex-tools``
``cli/clientgen/client.*.j2``            the clients ``narthex clients`` writes, owned by ``narthex-tools``
``output/help.txt.j2``                  the help of a command, of a group or of the app
======================================  ==============================================

``App(..., templates=Path("templates"))`` adds directories that are searched
first, so an app replaces one of them by putting a file of the same name in
one: ``templates/shell/bash.j2`` is the bash script,
``templates/agents/templates/Skill.md.j2`` the skill document, and
``templates/output/help.txt.j2`` the help. ``narthex/<name>`` always reaches the
built-in, which is what an override that only changes one part extends:
``{% extends "narthex/agents/templates/Skill.md.j2" %}``. A renderer
function calls ``ctx.render_template("invoice.txt.j2", value=invoice)`` to render
``templates/invoice.txt.j2`` with ``narthex.output.template``.

Nothing here imports the rest of narthex, and the modules that render import
this one where they use it, so an app that renders no template never loads
Jinja2.
"""

from __future__ import annotations

import re
import shlex
from typing import TYPE_CHECKING, Any

from .registry import packages as registered_packages

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

try:
    from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PackageLoader, PrefixLoader, StrictUndefined, select_autoescape
except ImportError as _absent:  # the one failure a user can fix by installing something
    from ..extras import missing

    raise missing("jinja2") from _absent

#: Where the built-in templates of each package live: the package and the directory in it.
_BUILTIN: dict[str, tuple[str, str]] = {
    "agents": ("narthex.agents", ""),
    "shell": ("narthex.shell", "templates"),
    "output": ("narthex.output", "templates"),
}


def _pad(value: Any, width: int) -> str:
    """The ``pad`` filter: a value in a column of ``width``, on the left."""
    return str(value).ljust(width)


def _backtick(value: Any) -> str:
    """The ``backtick`` filter: a value as Markdown code."""
    return f"`{value}`"


def _metavar(value: Any) -> str:
    """The ``metavar`` filter: a name as a placeholder is shown: ``dry-run`` is ``DRY_RUN``."""
    return re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_").upper()


def _shquote(value: Any) -> str:
    """The ``shquote`` filter: a value as one word of a POSIX shell command line."""
    return shlex.quote(str(value))


def environment(*, overrides: Iterable[Path] = ()) -> Environment:
    """The environment the templates are rendered with: HTML autoescaped, no silent gaps, one trailing newline kept.

    ``overrides`` are the directories searched before the built-ins, in order.
    A relative directory is relative to the working directory of the process.
    """
    packages = {**_BUILTIN, **{name: (package, "templates") for name, package in registered_packages().items()}}
    builtin = PrefixLoader({name: PackageLoader(package, where) for name, (package, where) in packages.items()})
    loader = ChoiceLoader([FileSystemLoader([str(directory) for directory in overrides]), builtin, PrefixLoader({"narthex": builtin})])
    env = Environment(
        loader=loader,
        autoescape=select_autoescape(
            enabled_extensions=("html", "htm", "xml", "html.j2", "htm.j2", "xml.j2"),
            default_for_string=False,
            default=False,
        ),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )
    env.filters["pad"] = _pad
    env.filters["backtick"] = _backtick
    env.filters["metavar"] = _metavar
    env.filters["shquote"] = _shquote
    return env


def render(template: str, /, *, overrides: Iterable[Path] = (), **context: Any) -> str:
    """The template ``template`` rendered with ``context``: the override of that name if there is one, else the built-in.

    A name or a value the template uses and the context does not have is a
    ``jinja2.UndefinedError``, not an empty string.
    """
    return environment(overrides=overrides).get_template(template).render(**context)
