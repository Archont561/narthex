"""The command loader: import each command group and flatten it into the root app.

A command's declaration and handler live together in one module under
``command_groups``. Each module exports one namespace-only ``CommandGroup``;
this module collects them in CLI order and includes them with ``flatten=True``.
"""

from __future__ import annotations

from narthex_tools.cli.app import app
from narthex_tools.cli.command_groups.add import group as add
from narthex_tools.cli.command_groups.check import group as check
from narthex_tools.cli.command_groups.clients import group as clients
from narthex_tools.cli.command_groups.commands import group as commands
from narthex_tools.cli.command_groups.deps import group as deps
from narthex_tools.cli.command_groups.docs import group as docs
from narthex_tools.cli.command_groups.doctor import group as doctor
from narthex_tools.cli.command_groups.explain import group as explain
from narthex_tools.cli.command_groups.ir import group as ir
from narthex_tools.cli.command_groups.manifest import group as manifest
from narthex_tools.cli.command_groups.new import group as new
from narthex_tools.cli.command_groups.routes import group as routes
from narthex_tools.cli.command_groups.run import group as run
from narthex_tools.cli.command_groups.test import group as test
from narthex_tools.cli.command_groups.version import group as version

#: One group per command. These are flattened in the order the root help displays them.
groups = (add, check, clients, commands, ir, docs, explain, manifest, new, doctor, test, routes, deps, run, version)

for command_group in groups:
    app.include(command_group, flatten=True)

__all__ = ["groups"]
