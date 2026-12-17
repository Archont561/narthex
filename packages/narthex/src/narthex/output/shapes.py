"""What a value is, for whatever lays it out: a scalar as text, a value as a mapping, a value on one line.

Nothing here draws. ``scalar`` says whether a value is one piece of text,
``as_mapping`` reads a record as ``name -> value``, ``inline`` writes any value
in one line, and ``candidates`` lists the keys a renderer is looked up by.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Any, cast

from ..core.codecs import codec
from ..core.reflect import BUILTIN_CONTAINERS, instance_of, shape_key


def scalar(value: Any) -> str | None:
    """The text of a scalar value, or ``None`` when the value is a container or an object."""
    return codec.text_of(value)


def as_mapping(value: Any) -> Mapping[str, Any] | None:
    """A value as ``name -> value``: a mapping itself, a dataclass, a NamedTuple, a pydantic model or a plain object."""
    obj: object = value
    if instance_of(obj, Mapping):
        return cast("Mapping[str, Any]", obj)
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj) if f.repr}
    if instance_of(obj, tuple) and hasattr(obj, "_fields"):
        names: Sequence[str] = obj._fields
        return dict(zip(names, cast("Sequence[Any]", obj), strict=True))
    model_fields = getattr(obj, "model_fields", None)
    if instance_of(model_fields, dict):
        return {str(name): getattr(obj, name) for name in cast("dict[str, Any]", model_fields)}
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return {name: item for name, item in vars(obj).items() if not name.startswith("_")}
    return None


def inline(value: Any) -> str:
    """A one-line form of any value, for a table cell."""
    text = scalar(value)
    if text is not None:
        return text
    mapping = as_mapping(value)
    if mapping is not None:
        return ", ".join(f"{key}={inline(item)}" for key, item in mapping.items())
    if instance_of(value, (list, tuple, set, frozenset)):
        return ", ".join(inline(item) for item in cast("list[Any]", value))
    return str(value)


def candidates(value: object, shape: Any = None) -> list[tuple[Any, bool]]:
    """The renderer keys to try for ``value``, most specific first; the flag says the key applies per item."""
    out: list[tuple[Any, bool]] = []
    seen: set[Any] = set()

    def add(key: Any, per_item: bool) -> None:
        if key is not None and key not in seen:
            seen.add(key)
            out.append((key, per_item))

    if shape is not None:
        add(shape_key(shape), False)
    if instance_of(value, (list, tuple, set, frozenset)):
        items = cast("Sequence[Any]", value)
        for cls in type(value).__mro__:
            if cls not in BUILTIN_CONTAINERS and cls is not object:
                add(cls, False)
        present = [item for item in items if item is not None]
        for cls in _uniform_types(present):
            add(("seq", cls), False)
        for cls in BUILTIN_CONTAINERS:
            if isinstance(value, cls):
                add(cls, False)
                break
        for cls in _distinct_types(present):
            add(cls, True)
    elif instance_of(value, Mapping):
        mapping = cast("Mapping[object, Any]", value)
        for cls in type(value).__mro__:
            if cls is not dict and cls is not object:
                add(cls, False)
        keys = _uniform_types(list(mapping))
        values = _uniform_types([item for item in mapping.values() if item is not None])
        if keys and values:
            add(("map", keys[0], values[0]), False)
        add(dict, False)
    else:
        for cls in type(value).__mro__:
            if cls is not object:
                add(cls, False)
    return out


def _distinct_types(items: list[object]) -> list[type]:
    out: list[type] = []
    for item in items:
        cls = type(item)
        if cls not in out:
            out.append(cls)
    return out


def _uniform_types(items: list[object]) -> list[type]:
    return [cls for cls in _distinct_types(items) if all(isinstance(item, cls) for item in items)]
