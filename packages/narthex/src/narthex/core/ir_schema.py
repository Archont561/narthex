"""Strict validation of an IR version-1 document.

This module is the explicitly strict Python side of the IR contract.  It is
separate from :mod:`narthex.core.serialize`'s lightweight walkers: those walkers
only check the version and project command descriptors, whereas this validator
checks every declared object shape and refuses unknown or missing keys.

The messages are the Python oracle for the native reader's refusal fixtures.
Keep the two implementations' validation order and JSON-path spelling in step;
``tools/tests/test_ir_fixtures.py`` and the Rust stage tests exercise both sides.
``$defs`` entries and input defaults/choices are JSON data, not IR declarations,
so their contents are deliberately not traversed as command schemas.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, NoReturn, cast

from .declarations.base import IR_VERSION
from .errors import NarthexError

PathPart = str | int
JsonPath = tuple[PathPart, ...]
ItemReader = Callable[[Any, JsonPath], None]


def _path(path: JsonPath) -> str:
    """Spell a path the way doc-19 and the native reader do."""
    if not path:
        return "the root"
    text = ""
    for part in path:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += ("." if text else "") + part
    return text


def _kind(value: Any) -> str:
    """The JSON type name used in a refusal; booleans are not integers."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, Mapping):
        return "object"
    return type(value).__name__


def _expected(what: str, path: JsonPath, found: Any) -> NoReturn:
    raise NarthexError(f"expected {what} at {_path(path)}, found {_kind(found)}")


def _object(value: Any, path: JsonPath) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _expected("object", path, value)
    return cast("Mapping[str, Any]", value)


def _string(value: Any, path: JsonPath) -> None:
    if not isinstance(value, str):
        _expected("string", path, value)


def _nullable_string(value: Any, path: JsonPath) -> None:
    if value is not None and not isinstance(value, str):
        _expected("string or null", path, value)


def _boolean(value: Any, path: JsonPath) -> None:
    if not isinstance(value, bool):
        _expected("boolean", path, value)


def _nullable_boolean(value: Any, path: JsonPath) -> None:
    if value is not None and not isinstance(value, bool):
        _expected("boolean or null", path, value)


def _integer(value: Any, path: JsonPath) -> None:
    # serde_json's reader accepts signed 64-bit JSON integers, not Python's
    # unbounded ints or floats with an integral value.
    if isinstance(value, bool) or not isinstance(value, int) or not -(2**63) <= value < 2**63:
        _expected("integer", path, value)


def _list(value: Any, path: JsonPath, item: ItemReader) -> None:
    if not isinstance(value, list):
        _expected("array", path, value)
    for index, element in enumerate(value):
        item(element, (*path, index))


def _opaque(_value: Any, _path: JsonPath) -> None:
    """Choices and other payload values have no IR declaration shape."""


def _unknown_keys(document: Mapping[str, Any], path: JsonPath, known: tuple[str, ...]) -> None:
    for key in document:
        if key not in known:
            raise NarthexError(f"unknown key '{key}' at {_path(path)}")


def _required(document: Mapping[str, Any], key: str, path: JsonPath) -> Any:
    if key not in document:
        raise NarthexError(f"missing required key '{key}' at {_path(path)}")
    return document[key]


def _string_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    _string(_required(document, key, path), (*path, key))


def _nullable_string_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    _nullable_string(_required(document, key, path), (*path, key))


def _boolean_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    _boolean(_required(document, key, path), (*path, key))


def _nullable_boolean_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    _nullable_boolean(_required(document, key, path), (*path, key))


def _optional_string_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    if key in document:
        _string(document[key], (*path, key))


def _optional_integer_at(document: Mapping[str, Any], key: str, path: JsonPath) -> None:
    if key in document:
        _integer(document[key], (*path, key))


def _required_list(document: Mapping[str, Any], key: str, path: JsonPath, item: ItemReader) -> None:
    _list(_required(document, key, path), (*path, key), item)


def _nullable_list(document: Mapping[str, Any], key: str, path: JsonPath, item: ItemReader) -> None:
    value = _required(document, key, path)
    if value is not None:
        _list(value, (*path, key), item)


def _nullable_object(document: Mapping[str, Any], key: str, path: JsonPath, item: ItemReader) -> None:
    value = _required(document, key, path)
    if value is not None:
        item(value, (*path, key))


def _version(document: Mapping[str, Any]) -> None:
    if "ir" not in document:
        raise NarthexError(f"missing IR version; expected {IR_VERSION}")
    found = document["ir"]
    if isinstance(found, bool) or not isinstance(found, int) or found != IR_VERSION:
        raise NarthexError(f"unsupported IR version {found!r}; this narthex reads {IR_VERSION}")


def _node_keys(is_root: bool) -> tuple[str, ...]:
    keys = (
        "kind",
        "name",
        "help",
        "mcp",
        "hooks",
        "renderers",
        "command",
        "commands",
        "apps",
        "problems",
        "settings",
    )
    return (*keys, "ir", "$defs") if is_root else keys


_FULL_KEYS = ("help", "mcp", "hooks", "renderers", "command", "commands", "apps", "settings")


def _node(value: Any, path: JsonPath, *, is_root: bool = False) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, _node_keys(is_root))
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _required_list(document, "problems", path, _problem)

    building = any(key in document for key in _FULL_KEYS)
    if building:
        _string_at(document, "help", path)
        _nullable_boolean_at(document, "mcp", path)
        _required_list(document, "hooks", path, _hook)
        _required_list(document, "renderers", path, _renderer)
        _nullable_object(document, "command", path, _descriptor)
        _required_list(document, "commands", path, _mount)
        _required_list(document, "apps", path, lambda child, at: _node(child, at))

    if "settings" in document:
        settings = document["settings"]
        if settings is not None:
            _settings_body(settings, (*path, "settings"))


def _mount(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, ("kind", "name", "command"))
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _descriptor(_required(document, "command", path), (*path, "command"))


def _descriptor(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(
        document,
        path,
        (
            "kind",
            "name",
            "summary",
            "description",
            "returns",
            "mcp",
            "builtin",
            "context",
            "params",
            "depends",
            "module",
            "qualname",
            "file",
            "line",
            "source",
            "problems",
        ),
    )
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _string_at(document, "summary", path)
    _string_at(document, "description", path)
    _return_node(_required(document, "returns", path), (*path, "returns"))
    _nullable_boolean_at(document, "mcp", path)
    _boolean_at(document, "builtin", path)
    _boolean_at(document, "context", path)
    _required_list(document, "params", path, _input)
    _required_list(document, "depends", path, _dependency)
    _nullable_string_at(document, "module", path)
    _nullable_string_at(document, "qualname", path)
    _optional_string_at(document, "file", path)
    _optional_integer_at(document, "line", path)
    _optional_string_at(document, "source", path)
    _required_list(document, "problems", path, _problem)


def _input(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(
        document,
        path,
        (
            "kind",
            "name",
            "type",
            "positional",
            "flag",
            "required",
            "default",
            "choices",
            "help",
            "prompt",
            "secret",
            "env",
            "declared",
            "variadic",
        ),
    )
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _string_at(document, "type", path)
    _boolean_at(document, "positional", path)
    _nullable_string_at(document, "flag", path)
    _boolean_at(document, "required", path)
    _required(document, "default", path)
    _nullable_list(document, "choices", path, _opaque)
    _nullable_string_at(document, "help", path)
    _nullable_string_at(document, "prompt", path)
    _boolean_at(document, "secret", path)
    _nullable_string_at(document, "env", path)
    _string_at(document, "declared", path)
    _boolean_at(document, "variadic", path)


def _return_node(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, ("kind", "type", "qualnames"))
    _string_at(document, "kind", path)
    _nullable_string_at(document, "type", path)
    _required_list(document, "qualnames", path, _string)


def _dependency(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(
        document,
        path,
        ("kind", "name", "module", "qualname", "file", "line", "returns", "use_cache"),
    )
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _nullable_string_at(document, "module", path)
    _nullable_string_at(document, "qualname", path)
    _optional_string_at(document, "file", path)
    _optional_integer_at(document, "line", path)
    _return_node(_required(document, "returns", path), (*path, "returns"))
    _boolean_at(document, "use_cache", path)


def _hook(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(
        document,
        path,
        ("kind", "name", "module", "qualname", "file", "line", "source", "returns", "when"),
    )
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _nullable_string_at(document, "module", path)
    _nullable_string_at(document, "qualname", path)
    _optional_string_at(document, "file", path)
    _optional_integer_at(document, "line", path)
    _optional_string_at(document, "source", path)
    _return_node(_required(document, "returns", path), (*path, "returns"))
    _string_at(document, "when", path)


def _renderer(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(
        document,
        path,
        ("kind", "name", "module", "qualname", "file", "line", "source", "returns"),
    )
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _nullable_string_at(document, "module", path)
    _nullable_string_at(document, "qualname", path)
    _optional_string_at(document, "file", path)
    _optional_integer_at(document, "line", path)
    _optional_string_at(document, "source", path)
    _return_node(_required(document, "returns", path), (*path, "returns"))


def _problem(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, ("kind", "path", "message", "file", "line"))
    _string_at(document, "kind", path)
    _required_list(document, "path", path, _string)
    _string_at(document, "message", path)
    _optional_string_at(document, "file", path)
    _optional_integer_at(document, "line", path)


def _settings_body(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, ("kind", "name", "format", "fields"))
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _string_at(document, "format", path)
    _required_list(document, "fields", path, _setting)


def _setting(value: Any, path: JsonPath) -> None:
    document = _object(value, path)
    _unknown_keys(document, path, ("kind", "name", "type", "default", "secret", "help"))
    _string_at(document, "kind", path)
    _string_at(document, "name", path)
    _string_at(document, "type", path)
    _required(document, "default", path)
    _boolean_at(document, "secret", path)
    _nullable_string_at(document, "help", path)


def validate_document(document: Any) -> None:
    """Validate an IR v1 mapping, raising ``NarthexError`` on its first refusal.

    The validator intentionally does not mutate or normalize the mapping.  It
    validates the document envelope and declaration shapes, while leaving the
    contents of ``$defs`` and payload values opaque just as the native reader
    does.  Use this function instead of ``serialize.walk`` when strict reading
    is required; the walkers retain their lightweight contract.
    """
    root = _object(document, ())
    _version(root)
    _node(root, (), is_root=True)
    if "$defs" in root:
        _object(root["$defs"], ("$defs",))


__all__ = ["validate_document"]
