"""Small, framework-independent, version-checked readers for IR-shaped mappings.

The walkers are lightweight projections, not strict IR validators. Strict
schema validation is available through ``narthex.core.ir_schema.validate_document``
(also re-exported by ``narthex.core.serialize``) and the native IR reader; these
helpers check only the root version before traversing command descriptors.
"""

from __future__ import annotations

import types
import typing
from typing import Any, Literal, get_args, get_origin

from narthex_tools.contracts.records import ToolError

IR_VERSION = 1


def listed(value: Any) -> list[Any]:
    """Return a list value, or an empty list for other shapes."""
    return value if isinstance(value, list) else []


def text(value: Any) -> str | None:
    """Return a string value, or None for other shapes."""
    return value if isinstance(value, str) else None


def version(document: dict[str, Any] | typing.Mapping[str, Any]) -> int:
    """Validate and return the IR version marker."""
    if "ir" not in document:
        raise ToolError(f"missing IR version; expected {IR_VERSION}")
    found = document["ir"]
    if isinstance(found, bool) or not isinstance(found, int) or found != IR_VERSION:
        raise ToolError(f"unsupported IR version {found!r}; this narthex reads {IR_VERSION}")
    return found


def walk_unchecked(
    document: typing.Mapping[str, Any], path: tuple[str, ...] = ()
) -> typing.Iterator[tuple[tuple[str, ...], typing.Mapping[str, Any]]]:
    """Walk IR command descriptors without validating the version."""
    own = document.get("command")
    if own is not None:
        yield path, own
    for child in (*document.get("commands", ()), *document.get("apps", ())):
        yield from walk_unchecked(child, (*path, str(child["name"])))


def walk(document: typing.Mapping[str, Any], path: tuple[str, ...] = ()) -> typing.Iterator[tuple[tuple[str, ...], typing.Mapping[str, Any]]]:
    """Check the root version and walk commands without strict schema validation."""
    version(document)
    yield from walk_unchecked(document, path)


def type_name(ann: Any) -> str:
    """A readable annotation name without importing the reflection runtime."""
    while get_origin(ann) is typing.Annotated:
        ann = get_args(ann)[0]
    if ann is None or ann is type(None):
        return "None"
    if ann is Any:
        return "Any"
    if isinstance(ann, type):
        return ann.__name__
    origin = get_origin(ann)
    args = get_args(ann)
    if origin is Literal:
        return "Literal[" + ", ".join(repr(arg) for arg in args) + "]"
    if origin in (typing.Union, types.UnionType):
        return " | ".join(type_name(arg) for arg in args)
    if origin is not None:
        name = getattr(origin, "__name__", str(origin))
        return f"{name}[{', '.join(type_name(arg) for arg in args)}]" if args else name
    return str(ann)


__all__ = ["IR_VERSION", "listed", "text", "type_name", "version", "walk", "walk_unchecked"]
