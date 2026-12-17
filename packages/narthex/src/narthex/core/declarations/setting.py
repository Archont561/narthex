"""``Setting``: one field of a settings model, as a shape.

A setting is declared by a field of the settings model: what ``Field(...)`` in
the model says about it. The layers that carry its value are the settings
service's (``narthex.settings``), which is what says whether a type
can be a setting.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, ClassVar

from ..reflect import type_name
from .base import Shape, plain

if TYPE_CHECKING:
    from collections.abc import Callable


@dataclasses.dataclass(frozen=True)
class Setting(Shape):
    """One field of the settings model: what ``Field(...)`` in the model declares.

    A setting is a shape like any other: its initial value, its help text and
    whether it is secret. Whether its type is one the layers can carry is
    asked of the settings service, which reads them.
    """

    kind: ClassVar[str] = "setting"
    model: str
    name: str
    type: Any
    default: Any
    default_factory: Callable[[], Any] | None
    secret: bool
    help: str | None

    def fields(self) -> dict[str, Any]:
        """The fields of this setting in IR JSON, beside the common ones."""
        return {
            "type": type_name(self.type),
            "default": None if self.default_factory is not None else plain(self.default),
            "secret": self.secret,
            "help": self.help,
        }
