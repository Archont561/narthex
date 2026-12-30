"""The Narthex developer-tools composition root and console entry point."""

from __future__ import annotations

from pathlib import Path
from typing import Any, NoReturn

from narthex.agents import Agent
from narthex.app import App
from narthex.core.codecs import codec
from narthex.templating.registry import register_builtins
from narthex_tools import __version__, codecs, renderers
from narthex_tools.commands import register as register_commands
from narthex_tools.settings import NARTHEX_HELP

app: App[Any] = App(
    "narthex",
    version=__version__,
    help=NARTHEX_HELP,
    agent=Agent(name="narthex"),
    templates=Path("templates"),
)

# Registration is explicit: command modules never import the root app, so the
# dependency graph remains app -> commands -> providers -> lower layers.
register_commands(app)
renderers.register(app)
codecs.register(codec)
register_builtins({"cli": "narthex_tools.adapters"})


def main(argv: list[str] | None = None) -> NoReturn:
    """Run the developer command line and exit with its status."""
    app.run(argv)


__all__ = ["app", "main"]
