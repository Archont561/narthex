"""Conversions: a command-line token or a JSON value to the annotated type.

What converts is the converter of the framework, ``narthex.core.conversion.converter.converter``:
it holds the built-in conversions of ``narthex.core.conversion.builtins`` and every
conversion declared with ``@converter(type)``. A conversion of your own for a
type the framework does not know is a function::

    from narthex import converter

    @converter(date)
    def date_from_token(raw: str) -> date:
        return date.fromisoformat(raw)

Declaring it registers it with the converter, wherever its module is
imported. ``@converter(type, first=True)`` is asked before the built-in
conversions. A field's own ``Field(convert=...)`` still comes first: nothing
is asked of the converter for it.

What a conversion declares is all the framework needs to know about a type, so
the converter answers for every form of an annotation: ``schema(ann)`` is the
JSON Schema of an input, ``default_json(ann, value)`` the JSON form of its
default, and ``kind_of(value)`` the JSON kind of a raw value.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..errors import UsageError
from .converter import Conversion, Converter, kind_of
from .converter import converter as _converter

if TYPE_CHECKING:
    from collections.abc import Callable

#: The converter of the framework: what ``@converter(type)`` registers a conversion with.
converter: Converter = _converter

__all__ = [
    "Conversion",
    "Converter",
    "convert",
    "convert_json",
    "converter",
    "default_json",
    "kind_of",
    "schema",
    "validate",
]


def convert(ann: Any, raw: str, *, what: str, converter: Callable[[str], Any] | None = None) -> Any:
    """Convert one token to the value of an input: with the field's own ``converter`` when it has one."""
    return _converter.convert(ann, raw, what=what, converter=converter)


def convert_json(ann: Any, value: Any, *, what: str, converter: Callable[[str], Any] | None = None) -> Any:
    """Convert one JSON value (an MCP tool argument) to the value of an input."""
    return _converter.convert_json(ann, value, what=what, converter=converter)


def schema(ann: Any) -> dict[str, Any]:
    """The JSON Schema fragment of an annotation: what a value of the type arrives as."""
    return _converter.schema(ann)


def default_json(ann: Any, value: Any) -> Any:
    """The default of an input as a JSON argument of its type."""
    return _converter.default_json(ann, value)


def validate(value: Any, *, what: str, validator: Callable[[Any], Any] | None) -> Any:
    """A field's own rule on its final value; a violation is a usage error. Returns the value."""
    if validator is None:
        return value
    try:
        validator(value)
    except (ValueError, ArithmeticError) as exc:
        raise UsageError(f"invalid value for {what}: {exc}") from None
    return value
