"""The ``narthex`` command line supplied by the separate ``narthex-tools`` package.

Both the ``narthex`` console script and ``python -m narthex_tools`` run
``main``. The app is built with the runtime framework, so ``narthex shell``
provides completion and ``narthex agents mcp`` serves these commands to an agent.

Each command handler lives beside its declaration in a namespace group; the
``commands`` module flattens those groups into the root app. The runtime package
does not import this package.
"""

from narthex.templating.registry import register_builtins
from narthex_tools.cli import commands, renderers  # importing them registers the commands and the renderers
from narthex_tools.cli.app import app, main

register_builtins({"cli": "narthex_tools.cli"})

__all__ = ["app", "commands", "main", "renderers"]
