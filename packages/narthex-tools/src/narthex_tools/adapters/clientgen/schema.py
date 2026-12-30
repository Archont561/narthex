"""From a manifest to a type: the two halves of what a client has to name.

One half is the type of an *input*, which the manifest writes as a Python type
string (`Literal['a', 'b']`, `int`, `str | None`); the other is the type of a
*result*, which the manifest writes as a JSON Schema, possibly a `$ref` into
`$defs`. Both end in the same place: a name in the target language.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from narthex_tools.adapters.clientgen.schema_names import identifiers, type_name

if TYPE_CHECKING:
    from narthex_tools.adapters.clientgen.manifest import Command, Param

_PY_TYPES = {"str": "str", "int": "int", "float": "float", "bool": "bool", "None": "None"}


def py_type(param: Param) -> str:
    """The Python annotation for one input."""
    if param.choices:
        inner = ", ".join(f'"{value}"' for value in param.choices)
        base = f"Literal[{inner}]"
    elif param.type.startswith("list["):
        base = f"list[{param.type[5:-1]}]"
    else:
        base = _PY_TYPES.get(param.type, param.type)
    return base


_TS_TYPES = {"str": "string", "int": "number", "float": "number", "bool": "boolean"}


def ts_type(param: Param) -> str:
    """The TypeScript type for one input."""
    if param.choices:
        return " | ".join(f'"{value}"' for value in param.choices)
    if param.type.startswith("list["):
        inner = param.type[5:-1]
        return f"{_TS_TYPES.get(inner, inner)}[]"
    return _TS_TYPES.get(param.type, "string")


_RS_TYPES = {"str": "String", "int": "i64", "float": "f64", "bool": "bool"}
_RUST_VARIANT_RESERVED = {
    "Self",
    "Super",
    "Crate",
    "Type",
    "Match",
    "Ref",
    "Move",
    "Loop",
    "Use",
    "Mod",
    "Pub",
    "Fn",
    "Let",
    "Enum",
    "Struct",
    "Trait",
    "Impl",
    "Const",
    "Static",
    "Where",
    "Async",
    "Await",
    "Dyn",
}


def rs_type(param: Param) -> str:
    """The Rust type for one input, as an owned value in an argument struct."""
    inner = param.type[5:-1] if param.type.startswith("list[") else None
    if inner is not None:
        return f"Vec<{_RS_TYPES.get(inner, 'String')}>"
    if param.choices:
        return "String"
    return _RS_TYPES.get(param.type, "String")


def rs_param_name(name: str) -> str:
    """`invoice-id` / `invoice_id` -> `invoice_id`, safe in a Rust struct."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "value"


#: What a type is when nothing is known about it. The three words are the loosest
#: each language has, and they are the same decision in all three places that need
#: it -- so a document with no `$defs` and a schema fragment nobody described
#: cannot disagree about how open "open" is.
OPEN = {"python": "Any", "typescript": "unknown", "rust": "String"}


def type_from_schema(
    schema: dict[str, Any],
    target: str,
    *,
    defs: dict[str, Any] | None = None,
    model_names: dict[str, str] | None = None,
) -> str:
    """A target-language type for one JSON Schema fragment."""
    if not schema:
        return OPEN[target]
    if "$ref" in schema:
        key = str(schema["$ref"]).rsplit("/", 1)[-1]
        names = model_names or identifiers(defs or {}, target)
        return names.get(key, type_name(key))
    if "enum" in schema:
        return _enum_type(schema["enum"], target)
    if "anyOf" in schema:
        return _union_type(schema["anyOf"], target, defs=defs, model_names=model_names)
    kind = schema.get("type")
    if kind == "array":
        return _array_type(schema, target, defs=defs, model_names=model_names)
    if kind == "object":
        return _object_type(schema, target, defs=defs, model_names=model_names)
    return _scalar_type(kind, target)


def _enum_type(values: list[Any], target: str) -> str:
    """The target-language type of one inline JSON Schema enum."""
    if target == "typescript":
        return " | ".join(json.dumps(value) for value in values) or "never"
    if target == "python":
        return "Literal[" + ", ".join(repr(value) for value in values) + "]" if values else "Any"
    if values and all(isinstance(value, str) for value in values):
        return "String"
    if values and all(isinstance(value, bool) for value in values):
        return "bool"
    if values and all(isinstance(value, int) and not isinstance(value, bool) for value in values):
        return "i64"
    if values and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
        return "f64"
    return "Json"


def _union_type(
    choices: list[dict[str, Any]],
    target: str,
    *,
    defs: dict[str, Any] | None,
    model_names: dict[str, str] | None,
) -> str:
    """The target-language type of a JSON Schema union."""
    if target == "rust":
        non_null = [part for part in choices if part.get("type") != "null"]
        has_null = any(part.get("type") == "null" for part in choices)
        if has_null and len(non_null) == 1:
            inner = type_from_schema(non_null[0], target, defs=defs, model_names=model_names)
            return f"Option<{inner}>"
        return "Json"
    parts = [type_from_schema(part, target, defs=defs, model_names=model_names) for part in choices]
    return " | ".join(parts)


def _array_type(
    schema: dict[str, Any],
    target: str,
    *,
    defs: dict[str, Any] | None,
    model_names: dict[str, str] | None,
) -> str:
    """The target-language type of a JSON Schema array."""
    inner = type_from_schema(schema.get("items") or {}, target, defs=defs, model_names=model_names)
    return {"python": f"list[{inner}]", "typescript": f"{inner}[]", "rust": f"Vec<{inner}>"}[target]


def _object_type(
    schema: dict[str, Any],
    target: str,
    *,
    defs: dict[str, Any] | None,
    model_names: dict[str, str] | None,
) -> str:
    """The target-language type of an inline object schema."""
    if "additionalProperties" in schema:
        inner = type_from_schema(schema["additionalProperties"], target, defs=defs, model_names=model_names)
        return {"python": f"dict[str, {inner}]", "typescript": f"Record<string, {inner}>", "rust": "Json"}[target]
    return {"python": "dict[str, Any]", "typescript": "Record<string, unknown>", "rust": "Json"}[target]


def _scalar_type(kind: Any, target: str) -> str:
    """The target-language type of a scalar schema, open when its kind is unknown."""
    scalars = {
        "string": {"python": "str", "typescript": "string", "rust": "String"},
        "integer": {"python": "int", "typescript": "number", "rust": "i64"},
        "number": {"python": "float", "typescript": "number", "rust": "f64"},
        "boolean": {"python": "bool", "typescript": "boolean", "rust": "bool"},
        "null": {"python": "None", "typescript": "null", "rust": "Json"},
    }
    return scalars.get(str(kind), OPEN)[target]


def schema_includes_null(schema: dict[str, Any]) -> bool:
    """Whether a schema's top-level value may be null."""
    if schema.get("type") == "null":
        return True
    return any(schema_includes_null(part) for part in schema.get("anyOf") or ())


def return_type(
    command: Command,
    target: str,
    defs: dict[str, Any] | None,
    *,
    model_names: dict[str, str] | None = None,
) -> str:
    """The type a command's result has, using `$defs` when it is available.

    Primitive and container returns can be resolved from their annotation alone.
    Without `$defs`, an unresolved model stays open; with it, a `returns.ref`
    resolves to the model's name (TS/Rust) or is inlined (Python has no need to
    name it twice).
    """
    if not command.returns or command.returns.strip() == "None":
        return {"python": "None", "typescript": "void", "rust": "()"}[target]
    schema = resolve_returns(command, defs or {})
    if schema is None:
        return {"python": "Any", "typescript": "unknown", "rust": "String"}[target]
    return type_from_schema(schema, target, defs=defs, model_names=model_names)


def enum_variants(values: list[Any]) -> list[tuple[str, Any]]:
    """Stable, valid Rust variant names paired with their serialized enum values."""
    used = {"Unknown"}
    variants: list[tuple[str, Any]] = []
    for index, value in enumerate(values, start=1):
        if isinstance(value, str):
            words = re.findall(r"[A-Za-z0-9]+", value)
            base = "".join(word[:1].upper() + word[1:] for word in words)
        elif value is None:
            base = "Null"
        elif isinstance(value, bool):
            base = "True" if value else "False"
        else:
            base = f"Value{index}"
        if not base or base[0].isdigit() or base in _RUST_VARIANT_RESERVED:
            base = f"Value{base or index}"
        name = base
        suffix = 2
        while name in used:
            name = f"{base}{suffix}"
            suffix += 1
        used.add(name)
        variants.append((name, value))
    return variants


def resolve_returns(command: Command, defs: dict[str, Any]) -> dict[str, Any] | None:
    """The JSON Schema of a command's return, from the raw `returns.type`."""
    text = command.returns or ""
    if not text or text == "None":
        return None
    return _resolve_type_text(text, defs, command=command)


def _resolve_type_text(text: str, defs: dict[str, Any], *, command: Command) -> dict[str, Any] | None:
    """Resolve a supported return annotation recursively into its JSON Schema shape."""
    name = text.strip()
    for prefix in ("list[", "set[", "frozenset[", "tuple["):
        if name.startswith(prefix) and name.endswith("]"):
            inner = _resolve_type_text(name[len(prefix) : -1], defs, command=command)
            return {"type": "array", "items": inner} if inner is not None else None
    if " | " in name:
        parts = [_resolve_type_text(part, defs, command=command) for part in name.split(" | ")]
        if all(part is not None for part in parts):
            return {"anyOf": parts}
        return None
    return resolve_name(name, defs, command=command)


def resolve_name(name: str, defs: dict[str, Any], *, command: Command | None = None) -> dict[str, Any] | None:
    """`Invoice` -> the `$ref` of the definition it names, or None when it is not a model.

    The return carries two names for the same type: `type` is the short one a help
    screen shows (`Invoice`), and `qualnames` is the import path a definition is
    keyed by (`shop.models.Invoice`). Only the second can be looked up without
    guessing, so the short name is the fallback for a hand-authored document that
    does not carry the import path.
    """
    name = name.strip()
    if name in defs:
        return {"$ref": f"#/$defs/{name}"}
    for qualname in command.qualnames if command is not None else ():
        if qualname in defs:
            return {"$ref": f"#/$defs/{qualname}"}
    for key in defs:
        if type_name(key) == name:
            return {"$ref": f"#/$defs/{key}"}
    primitives = {
        "str": {"type": "string"},
        "int": {"type": "integer"},
        "float": {"type": "number"},
        "bool": {"type": "boolean"},
        "None": {"type": "null"},
    }
    return primitives.get(name)
