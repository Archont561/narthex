"""``Renderer``: a function that gives one data shape its text view."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..reflect import shape_key, type_name
from .base import Declaration

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..problems import Problem
    from .group import CommandGroup


class Renderer(Declaration):
    """A function that renders one data shape as text.

    ``shape`` is a type expression: ``dict``, ``list``, ``Task``,
    ``list[Task]``, ``list[dict]``. The registered function takes ``(ctx,
    value)`` and returns text. It can build that text itself or call
    ``ctx.render_template(name, value=value)``. JSON output and MCP skip
    renderers and encode the value itself. The nearest group wins; two
    renderers for one shape in one group are a startup error.
    """

    kind = "renderer"

    def __init__(self, shape: Any, fn: Callable[..., Any]) -> None:
        super().__init__(fn, name=type_name(shape))
        self.shape = shape
        self.key = shape_key(shape)

    def problems(self) -> list[Problem]:
        """What stops this renderer from being declared."""
        if self.key is None:
            return [self.problem(f"renderer shape {self.shape!r} is not a class, list[...] or dict[...]")]
        return []

    def register(self, group: CommandGroup[Any]) -> None:
        """Declare this renderer under ``group``; the first renderer of a shape wins."""
        declared = group.declarations
        if self.key is not None and any(other.key == self.key for other in declared.renderers):
            declared.problems.append(self.problem(f"two renderers for {self.shape!r}"))
            return
        declared.renderers.append(self)
