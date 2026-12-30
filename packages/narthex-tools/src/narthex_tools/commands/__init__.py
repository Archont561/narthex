"""Command declarations and explicit registration on the composition root."""

from __future__ import annotations

from typing import Any

from narthex_tools.commands.add import group as add
from narthex_tools.commands.check import group as check
from narthex_tools.commands.clients import group as clients
from narthex_tools.commands.commands import group as commands
from narthex_tools.commands.deps import group as deps
from narthex_tools.commands.docs import group as docs
from narthex_tools.commands.doctor import group as doctor
from narthex_tools.commands.explain import group as explain
from narthex_tools.commands.ir import group as ir
from narthex_tools.commands.manifest import group as manifest
from narthex_tools.commands.new import group as new
from narthex_tools.commands.routes import group as routes
from narthex_tools.commands.run import group as run
from narthex_tools.commands.test import group as test
from narthex_tools.commands.version import group as version

GROUPS = (add, check, clients, commands, ir, docs, explain, manifest, new, doctor, test, routes, deps, run, version)


def register(app: Any) -> None:
    """Flatten each command group onto the root app in display order."""
    for command_group in GROUPS:
        app.include(command_group, flatten=True)


__all__ = ["GROUPS", "register"]
