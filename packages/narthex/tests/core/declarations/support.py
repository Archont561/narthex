"""What the tests of the declarations share: a context, a dependency, a command and the group that has one of each."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from narthex import AppContext, CommandGroup, Depends, Field

Ctx = AppContext[Any]


def get_prefix(ctx: Ctx) -> str:
    """A dependency."""
    return "hello"


def greet(ctx: Ctx, who: str = Field("world", help="Who to greet"), prefix: str = Depends(get_prefix)) -> str:
    """Greet someone."""
    return f"{prefix}, {who}!"


@dataclass
class Model:
    """The settings of the test app."""

    name: str = Field("world", help="Who to greet")


def tools() -> CommandGroup[Ctx]:
    """A group with one command, one renderer and one hook."""
    group: CommandGroup[Ctx] = CommandGroup("tools", help="Things to do.")

    @group.cmd
    def hello(ctx: Ctx, who: str = Field("world", help="Who to greet"), prefix: str = Depends(get_prefix)) -> str:
        """Say hello."""
        return f"{prefix}, {who}"

    @group.renderer(dict[str, Any])
    def mapping(ctx: Ctx, value: dict[str, Any]) -> str:
        """A mapping as text."""
        return "{" + ", ".join(f"{key}={value[key]}" for key in value) + "}"

    @group.before
    def note(ctx: Ctx) -> None:
        """Say nothing."""

    return group
