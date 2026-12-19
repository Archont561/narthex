"""What ``Depends(get_crossgrain)`` provides: the port, wired once by the app.

The provider never imports an adapter -- that edge is the one the sibling
contract forbids, and it is the composition root's (``narthex_repo.app``) job to
call ``wire_crossgrain`` with the process-backed port. A test never wires at
all: it replaces the provider with a fake through ``run(..., replace=...)``.
"""

from __future__ import annotations

from typing import Any

from narthex import NarthexError
from narthex.runtime.context import AppContext  # noqa: TC001  # get_crossgrain is a reflected dependency
from narthex_repo.ports import CrossgrainPort  # noqa: TC001  # the return hint is resolved when the provider is called

#: The implementation the running app answers with; the composition root sets it once.
_wired: CrossgrainPort | None = None


def wire_crossgrain(port: CrossgrainPort) -> None:
    """Give the provider its implementation: ``narthex_repo.app`` calls this once, at import."""
    global _wired
    _wired = port


def get_crossgrain(ctx: AppContext[Any]) -> CrossgrainPort:
    """The Crossgrain of the running app: what ``Depends(get_crossgrain)`` hands a command."""
    if _wired is None:
        raise NarthexError("Crossgrain is not wired; import narthex_repo.app before running a command")
    return _wired
