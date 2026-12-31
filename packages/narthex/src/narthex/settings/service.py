"""The low-level registry for the built-in settings command group."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..core.declarations.group import CommandGroup


def _missing_group() -> CommandGroup[Any]:
    raise RuntimeError("the built-in command group is not registered")


_group_factory = _missing_group


def register_group(factory: Callable[[], CommandGroup[Any]]) -> None:
    """Register the built-in command group with the composition root."""
    global _group_factory
    _group_factory = factory


def command_group() -> CommandGroup[Any]:
    """Return the registered built-in command group."""
    return _group_factory()
