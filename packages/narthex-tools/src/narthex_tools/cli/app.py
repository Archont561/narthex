"""The ``narthex`` app itself.

The instance lives here, separate from its command modules. Each module under
``narthex_tools.cli.command_groups`` declares one handler on a plain group;
``narthex_tools.cli.commands`` imports those groups and flattens them into this
app. ``narthex_tools.cli.renderers`` registers how their data prints.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, NoReturn

from narthex.agents import Agent
from narthex.app import App
from narthex_tools import __version__

NARTHEX_HELP = "Build command-line tools: check one, start one, run one."

#: The root app. Everything else is attached to this instance from the other modules.
#: Its templates come from ``./templates`` when the project it is run in has them.
app: App[Any] = App(
    "narthex",
    version=__version__,
    help=NARTHEX_HELP,
    agent=Agent(name="narthex"),
    templates=Path("templates"),
)


def main(argv: list[str] | None = None) -> NoReturn:
    """The ``narthex`` entry point: run the command line and exit with its code."""
    app.run(argv)
