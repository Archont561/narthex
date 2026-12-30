"""Target-specific identifiers for generated model types and fields."""

from __future__ import annotations

import builtins
import re
from typing import Any

from narthex_tools.adapters.clientgen.naming import allocate_identifiers

_PYTHON_MODEL_RESERVED = frozenset(dir(builtins)) | frozenset(
    {
        "asyncio",
        "json",
        "shlex",
        "subprocess",
        "dataclass",
        "Any",
        "Callable",
        "Literal",
        "Type",
        "TypeVar",
        "cast",
        "T",
        "_NO_OUTPUT",
        "_MODEL_SCHEMAS",
        "_MODEL_TYPES",
        "_MODEL_FIELDS",
        "_matches_schema",
        "_decode_value",
    }
)
_TYPESCRIPT_MODEL_RESERVED = frozenset(
    {
        "Array",
        "Boolean",
        "Error",
        "Number",
        "Object",
        "Promise",
        "Record",
        "String",
        "Symbol",
        "ClientError",
        "RunOptions",
        "buildArgv",
        "run",
        "execFile",
        "JSON",
    }
)
_RUST_MODEL_RESERVED = frozenset(
    {
        "Client",
        "ClientError",
        "Json",
        "Command",
        "String",
        "Vec",
        "Option",
        "Result",
        "Default",
        "bool",
        "char",
        "str",
        "i8",
        "i16",
        "i32",
        "i64",
        "i128",
        "isize",
        "u8",
        "u16",
        "u32",
        "u64",
        "u128",
        "usize",
        "f32",
        "f64",
    }
)


def _model_reserved(target: str) -> frozenset[str]:
    """Names the emitted support code already occupies in the target module."""
    if target == "python":
        return _PYTHON_MODEL_RESERVED
    if target == "typescript":
        return _TYPESCRIPT_MODEL_RESERVED
    if target == "rust":
        return _RUST_MODEL_RESERVED
    raise ValueError(f"unknown target {target!r}")


def type_name(key: str) -> str:
    """The raw target-independent name derived from one definition key."""
    last = key.rsplit(".", 1)[-1]
    return re.sub(r"\W", "_", last).strip("_") or "Model"


def identifiers(
    defs: dict[str, Any],
    target: str = "typescript",
    *,
    reserved: set[str] | frozenset[str] = frozenset(),
) -> dict[str, str]:
    """The valid, unique target-language identifier assigned to each definition key."""
    allocated = allocate_identifiers(
        (type_name(key) for key in defs),
        target,
        reserved=(*_model_reserved(target), *reserved),
        fallback="Model",
        collision_separator="",
    )
    return dict(zip(defs, allocated, strict=True))


def field_identifiers(properties: dict[str, Any], target: str) -> dict[str, str]:
    """Map JSON property keys to valid, unique struct/dataclass field names."""
    reserved: set[str] = set()
    normalize = None
    if target == "python":
        # These names are special to ``object`` or dataclasses; emitting them as
        # dataclass fields can replace generated methods or break construction.
        reserved.update(dir(object))
        reserved.update(
            {
                "self",
                "__annotations__",
                "__builtins__",
                "__classcell__",
                "__doc__",
                "__module__",
                "__name__",
                "__qualname__",
                "__dataclass_fields__",
                "__dataclass_params__",
                "__match_args__",
                "__post_init__",
                "__slots__",
                "__weakref__",
            }
        )

        def python_field_name(name: str) -> str:
            """Avoid Python's class-name mangling for generated dataclass fields."""
            if name in reserved:
                return name.strip("_") or "field"
            if name.startswith("__") and not name.endswith("__"):
                return f"field_{name.lstrip('_')}"
            return name

        normalize = python_field_name
    allocated = allocate_identifiers(properties, target, reserved=reserved, fallback="field", normalize=normalize)
    return dict(zip(properties, allocated, strict=True))


def by_identifier(
    defs: dict[str, Any],
    target: str = "rust",
    *,
    model_names: dict[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    """`$defs` re-keyed by the identifier each definition is emitted under."""
    names = model_names or identifiers(defs, target)
    return {names[key]: schema for key, schema in defs.items()}
