"""``$defs``: the shape of every model a document's returns name, as JSON Schema.

A return carries ``type`` (a name for a person) and ``qualnames`` (the import
paths, for a reader that has never imported the app). Neither says what the model
*is*: a client generator holding ``"type": "Invoice"`` can only write
``Promise<unknown>``.

So the document carries a definitions table, in JSON Schema's own vocabulary:

    "returns": { "kind": "return", "type": "Invoice", "qualnames": ["shop.Invoice"] }
    ...
    "$defs": { "shop.Invoice": { "type": "object", ... } }

``$ref`` and ``$defs`` are JSON Schema's, so a consumer that already follows
references (OpenAPI 3.1 is JSON Schema) needs to learn nothing new, and the
definitions are named by import path because that is the one name a second
process can resolve.

What is described, and how a field's requiredness is decided:

=====================  =========================================
dataclass              a field with no default is required
TypedDict              ``__required_keys__``; ``total=False`` is not required
NamedTuple             every field, in order; a ``_field_defaults`` entry is not required
pydantic v2            ``model_fields``; ``is_required()`` decides
Enum                   its members' values, as ``enum``
plain object           its own annotated public attributes, all required
=====================  =========================================

Anything else is refused by name, with the reason, rather than guessed at: a
generator that is handed a plausible shape it cannot rely on is worse off than
one that is told the shape is unknown. A recursive model is refused for the same
reason -- a ``$ref`` cycle is valid JSON Schema and nothing here checks that a
consumer terminates on one.

Nothing in this module imports the app's modules. It reads classes the writing
process already has, so collecting a schema can never run application code.
"""

from __future__ import annotations

import dataclasses
import enum
import types
import typing
from typing import Any, cast

from .problems import Problem
from .reflect import hints_of, instance_of, strip_annotated

#: Annotations that are a JSON value already, and need no ``$defs`` entry.
PRIMITIVES: dict[Any, dict[str, Any]] = {
    str: {"type": "string"},
    int: {"type": "integer"},
    float: {"type": "number"},
    bool: {"type": "boolean"},
    type(None): {"type": "null"},
}

#: The module paths that make a class a primitive: builtins need no import.
_BUILTINS = "builtins"

#: The most of a type graph one model may reach before it is refused.
MAX_DEPTH = 12

#: How a model is described, for ``x-narthex-model``: what a generator has to import.
MODEL_KINDS = ("dataclass", "typeddict", "namedtuple", "pydantic", "enum", "plain")


class Unresolvable(Exception):
    """A return cannot be described as a schema; the message says why, and names nothing it did not check."""


def model_kind(cls: type, *, plain: bool = False) -> str | None:
    """``dataclass``, ``typeddict``, ``namedtuple``, ``pydantic``, ``enum``, ``plain`` -- or ``None``.

    Order matters: a pydantic model is also a class with attributes, and a
    ``NamedTuple`` is a tuple subclass, so the narrower test comes first. An
    ``Enum`` comes before ``plain`` because its members are values, not fields.

    ``plain`` is the last resort and the only one that depends on ``strict``: a
    class that is none of the others, with annotated attributes of its own, is
    described from those annotations. That is what ``narthex.output.shapes``
    already does with such an object when it renders it -- ``vars()`` minus the
    private names -- so the schema and the output agree. ``strict`` turns it off;
    a class with no annotations of its own is refused either way, because a
    schema for it would describe nothing.
    """
    if typing.is_typeddict(cls):
        return "typeddict"
    if dataclasses.is_dataclass(cls) and isinstance(cls, type):
        return "dataclass"
    if issubclass(cls, enum.Enum):
        return "enum"
    if hasattr(cls, "model_fields") and hasattr(cls, "model_json_schema"):
        return "pydantic"
    if issubclass(cls, tuple) and hasattr(cls, "_fields"):
        return "namedtuple"
    if not plain:
        return None
    if any(not name.startswith("_") for name in getattr(cls, "__annotations__", {})):
        return "plain"
    return None


def fields_of(cls: type, kind: str) -> list[tuple[str, Any, bool]]:
    """``(name, annotation, required)`` for each field of a model, in declaration order.

    A field whose annotation cannot be resolved is annotated ``Any``, which
    ``schema_of`` renders as the empty schema -- an unknown field on a model
    that is otherwise known, rather than a refused model.
    """
    if kind == "enum":
        return []
    hints = hints_of(cls) or {}
    if kind == "plain":
        # Whatever the class's own annotations say; a private name is not output.
        return [(name, hint, True) for name, hint in hints.items() if not name.startswith("_")]
    if kind == "dataclass":
        rows: list[tuple[str, Any, bool]] = []
        for field in dataclasses.fields(cls):
            defaulted = field.default is not dataclasses.MISSING or field.default_factory is not dataclasses.MISSING
            rows.append((field.name, hints.get(field.name, Any), not defaulted))
        return rows
    if kind == "typeddict":
        required_names: set[str] = set(getattr(cls, "__required_keys__", ()))
        return [(name, hint, name in required_names) for name, hint in hints.items()]
    if kind == "namedtuple":
        defaulted_names: dict[str, Any] = getattr(cls, "_field_defaults", {})
        return [(name, hints.get(name, Any), name not in defaulted_names) for name in getattr(cls, "_fields", ())]
    if kind == "pydantic":
        rows = []
        for name, model_field in cls.model_fields.items():  # type: ignore[attr-defined]
            asked = getattr(model_field, "is_required", None)
            rows.append((name, hints.get(name, Any), bool(asked() if callable(asked) else True)))
        return rows
    raise Unresolvable(f"{getattr(cls, '__name__', cls)!r} is not a model")


def schema_of(annotation: Any, *, defs: dict[str, Any], stack: tuple[str, ...] = (), depth: int = 0, strict: bool = False) -> dict[str, Any]:
    """The JSON Schema of one annotation, adding every model it reaches to ``defs`` by import path.

    The returned schema either holds primitives inline or is a ``$ref`` to an
    entry this call put in ``defs``. ``stack`` is the models already being
    described on this path, so a cycle is refused instead of walked to its
    depth limit.
    """
    if depth > MAX_DEPTH:
        raise Unresolvable("the type graph is deeper than any return value a command can produce")
    annotation = strip_annotated(annotation)
    if annotation is Any:
        return {}
    if annotation in PRIMITIVES:
        return dict(PRIMITIVES[annotation])

    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)

    if origin is typing.Literal:
        return {"enum": list(args)}
    if origin in (typing.Union, types.UnionType):
        return {"anyOf": [schema_of(arg, defs=defs, stack=stack, depth=depth + 1, strict=strict) for arg in args]}
    if origin is dict:
        if len(args) == 2 and args[0] is str:
            return {"type": "object", "additionalProperties": schema_of(args[1], defs=defs, stack=stack, depth=depth + 1, strict=strict)}
        return {"type": "object"}
    if origin in (list, set, frozenset, tuple):
        return _sequence(args, is_tuple=origin is tuple, defs=defs, stack=stack, depth=depth, strict=strict)

    if not isinstance(annotation, type):
        raise Unresolvable(f"no schema for {annotation!r}; annotate the return with a model class")
    if annotation.__module__ == _BUILTINS:
        raise Unresolvable(f"{annotation.__name__} is not a type a manifest can describe")

    kind = model_kind(annotation, plain=not strict)
    if kind is None:
        raise Unresolvable(
            f"{annotation.__module__}.{annotation.__qualname__} is neither a dataclass, a TypedDict, a NamedTuple, an Enum nor a pydantic model"
        )

    name = f"{annotation.__module__}.{annotation.__qualname__}"
    if name in stack:
        chain = " -> ".join((*stack, name))
        raise Unresolvable(f"{chain}: a recursive model needs a $ref cycle this version does not check")
    if name in defs:
        return {"$ref": f"#/$defs/{name}"}

    # Reserve the name before walking, so a model that refers to itself through a
    # container is caught by ``stack`` and a second use does not rebuild it.
    defs[name] = {}
    body = _body_of(annotation, kind, name, defs=defs, stack=(*stack, name), depth=depth + 1, strict=strict)
    defs[name] = body
    return {"$ref": f"#/$defs/{name}"}


def _sequence(args: tuple[Any, ...], *, is_tuple: bool, defs: dict[str, Any], stack: tuple[str, ...], depth: int, strict: bool) -> dict[str, Any]:
    """A JSON Schema array: its one item type, or nothing when it has none to describe.

    ``tuple[Line, ...]`` is the homogeneous spelling and is an array of lines --
    the ``...`` is the point of it, not a second type. ``tuple[int, int]`` is
    symmetric and is likewise an array of integers. ``tuple[int, str]`` is
    positional: JSON Schema 2020-12 spells that ``prefixItems``, which this
    version does not write yet, so it says the items are unconstrained rather
    than saying something false.
    """
    if not args:
        return {"type": "array"}
    if is_tuple and args[-1] is Ellipsis:
        # `tuple[Line, ...]` is the homogeneous spelling: every item is a Line.
        return {"type": "array", "items": schema_of(args[0], defs=defs, stack=stack, depth=depth + 1, strict=strict)}
    symmetric = len(set(args)) == 1
    if is_tuple and not symmetric:
        # `tuple[int, str]` is positional, and `prefixItems` is not written yet.
        return {"type": "array"}
    return {"type": "array", "items": schema_of(args[0], defs=defs, stack=stack, depth=depth + 1, strict=strict)}


def _body_of(cls: type, kind: str, name: str, *, defs: dict[str, Any], stack: tuple[str, ...], depth: int, strict: bool) -> dict[str, Any]:
    """The ``$defs`` entry of one model: its kind, and its fields as a JSON Schema object."""
    if kind == "enum":
        values = [member.value for member in cast("Any", cls)]
        body: dict[str, Any] = {"enum": values, "x-narthex-model": kind}
        return body
    properties: dict[str, Any] = {}
    required: list[str] = []
    for field_name, field_type, is_required in fields_of(cls, kind):
        properties[field_name] = schema_of(field_type, defs=defs, stack=stack, depth=depth, strict=strict)
        if is_required:
            required.append(field_name)
    body = {"type": "object", "properties": properties}
    if required:
        body["required"] = required
    body["x-narthex-model"] = kind
    return body


def collect(document: dict[str, Any], *, strict: bool = False) -> tuple[dict[str, Any], list[Problem]]:
    """Walk a document and return ``($defs, problems)``: every return's models, and every return that could not be described.

    ``problems`` is what makes a manifest honest: a return whose type cannot be
    described is named with the reason, so a consumer reads "not known" instead
    of an absent key that could mean either. Each one is a ``Problem`` with
    the command path it was found at, so it joins the document's own problems
    rather than being a second kind of string a consumer has to learn.

    ``strict`` refuses a class that is none of the named model families; by
    default such a class is described from its own annotations (``plain``).
    """
    defs: dict[str, Any] = {}
    problems: list[Problem] = []

    def visit(node: dict[str, Any], path: list[str]) -> None:
        """Collect one node and then its children; ``path`` is the words that reach it."""
        body = node.get("command")
        if instance_of(body, dict):
            owner = cast("dict[str, Any]", body)
            returns = owner.get("returns")
            if instance_of(returns, dict):
                for qualname in cast("dict[str, Any]", returns).get("qualnames") or ():
                    before = dict(defs)
                    try:
                        _define(qualname, defs=defs, strict=strict)
                    except Unresolvable as exc:
                        defs.clear()
                        defs.update(before)
                        # `path` already ends at this node's own command, so naming the
                        # function again would read "go go: ...".
                        problems.append(Problem(str(exc), tuple(path) or (str(owner.get("name", "?")),)))
            for renderer in node.get("renderers") or ():
                if instance_of(renderer, dict):
                    _define_renderer(renderer, defs=defs, strict=strict)
        children = [*(node.get("commands") or ()), *(node.get("apps") or ())]
        for child in children:
            if instance_of(child, dict):
                visit(child, [*path, str(child.get("name", ""))])

    visit(document, [])
    return defs, problems


def _define(qualname: str, *, defs: dict[str, Any], strict: bool = False) -> None:
    """Add the definition of one import path, or refuse with the reason."""
    cls = _class_of(qualname)
    if cls is None:
        raise Unresolvable(f"{qualname} is not a class this process can see")
    schema_of(cls, defs=defs, strict=strict)


def _define_renderer(renderer: dict[str, Any], *, defs: dict[str, Any], strict: bool = False) -> None:
    """A renderer describes whatever it is declared to describe, so its return is collected too."""
    returns = renderer.get("returns")
    if instance_of(returns, dict):
        for qualname in cast("dict[str, Any]", returns).get("qualnames") or ():
            _define(qualname, defs=defs, strict=strict)


def _class_of(qualname: str) -> type | None:
    """The class an import path names, among the modules already imported; nothing is imported here."""
    import sys

    parts = qualname.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        module_name, _, attribute = ".".join(parts[:cut]), None, ".".join(parts[cut:])
        module = sys.modules.get(module_name)
        if module is None:
            continue
        found: Any = module
        for name in attribute.split("."):
            found = getattr(found, name, None)
            if found is None:
                break
        if isinstance(found, type):
            return found
    return None
