"""``SerializedCommand``: a command read back from its descriptor.

It is the shape a linter asks about a document it did not write.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, cast

from ...utils import listed, text
from ..reflect import instance_of
from ..source import Facts
from .base import Shape
from .command import Input

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


class SerializedCommand(Shape):
    """A command read back from its descriptor: what a linter asks of a document it did not write."""

    kind: ClassVar[str] = "command"

    def __init__(self, descriptor: Mapping[str, Any]) -> None:
        self.descriptor = descriptor
        self.name = str(descriptor.get("name", ""))
        self.summary = text(descriptor.get("summary")) or ""
        self.description = text(descriptor.get("description")) or ""
        self.mcp = descriptor.get("mcp") if isinstance(descriptor.get("mcp"), bool) else None
        self.builtin = bool(descriptor.get("builtin"))
        self.facts = Facts(
            None,
            module=text(descriptor.get("module")),
            qualname=text(descriptor.get("qualname")),
            file=text(descriptor.get("file")),
            line=_number(descriptor.get("line")),
            source=text(descriptor.get("source")),
        )
        self.inputs = tuple(_input(item) for item in listed(descriptor.get("params")) if instance_of(item, dict))

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The command as IR JSON again: the descriptor it was read from."""
        facts = self.facts
        return {
            "kind": self.kind,
            "name": self.name,
            "summary": self.summary,
            "description": self.description,
            "returns": self.descriptor.get("returns"),
            "mcp": self.mcp,
            "builtin": self.builtin,
            "context": bool(self.descriptor.get("context")),
            "params": [item.to_ir() for item in self.inputs],
            "depends": listed(self.descriptor.get("depends")),
            **(facts.to_ir(base=base, source=source) if facts is not None else {}),
            "problems": listed(self.descriptor.get("problems")),
        }


def _input(item: Mapping[str, Any]) -> Input:
    """One input of a descriptor, as the shape the rules read."""
    choices = item.get("choices")
    chosen: tuple[Any, ...] | None = tuple(cast("list[Any]", choices)) if instance_of(choices, list) else None
    return Input(
        name=str(item.get("name", "")),
        type=item.get("type"),
        positional=bool(item.get("positional")),
        required=bool(item.get("required")),
        default=item.get("default"),
        default_factory=None,
        flag=text(item.get("flag")),
        choices=chosen,
        repeatable=False,
        negatable=False,
        help=text(item.get("help")),
        prompt=text(item.get("prompt")),
        secret=bool(item.get("secret")),
        convert=None,
        validate=None,
        env=text(item.get("env")),
        declared=str(item.get("declared", "plain")),
    )


def _number(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None
