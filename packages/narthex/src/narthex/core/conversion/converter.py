"""The converter: the conversion registered for each type an input is annotated with.

A conversion is a function registered for a type with ``converter``, the
converter of the framework::

    from narthex import converter

    @converter(date)
    def date_from_token(raw: str) -> date:
        return date.fromisoformat(raw)

The decorator registers the function at once and gives it back unchanged, so
by the time an app runs, every conversion its modules declare is registered.
A conversion takes the token; one that declares a second parameter is given
the annotation as well, which is what a conversion for a family of types
needs::

    @converter(enum.Enum)
    def enumeration(annotation: Any, raw: str) -> Any:
        return annotation(raw)

A type no conversion is registered for passes through as it is: that is what
an annotation the framework does not know is for. The built-in conversions
are declared in ``narthex.core.conversion.builtins``, in the order they are asked
in: an ``IntEnum`` is an enumeration before it is an integer.

What a conversion declares is all the framework needs to know about a type:
the token it takes says what it arrives as from the command line, ``json=``
what it arrives as from everywhere else. So the converter is also what answers
the JSON Schema of an annotation (``Converter.schema``), the JSON form of
an input's default (``Converter.default_json``) and whether a raw value is
of the kind the type arrives as (``kind_of``, ``Conversion.from_json``).
"""

from __future__ import annotations

import enum
import inspect
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from importlib import import_module
from typing import Any, TypeVar, cast, get_origin

from ..errors import UsageError
from ..reflect import base, callable_name, choices_of, instance_of, is_mapping, is_sequence, item_type, near

F = TypeVar("F", bound=Callable[..., Any])

#: The JSON kinds a value can arrive as: the JSON Schema type names, and ``enum`` for a choice of values.
JSON_KINDS = ("boolean", "integer", "number", "string", "enum")


def _arity(fn: Callable[..., Any]) -> int:
    """How a conversion is called: ``1`` for the token, ``2`` for the annotation and the token, ``0`` when it is neither.

    A parameter with a default is not one that is given: ``Decimal(value, context=None)``
    is a conversion that takes the token alone.
    """
    try:
        parameters = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return 1  # a callable that does not say what it takes is given the token
    positional = [item for item in parameters if item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD)]
    required = [item for item in positional if item.default is item.empty]
    if len(required) > 2:
        return 0
    if len(required) == 2:
        return 2
    return 1 if positional or any(item.kind is item.VAR_POSITIONAL for item in parameters) else 0


@dataclass(frozen=True)
class Conversion:
    """One conversion: the type it is registered for, the function, and the JSON kind a value of that type arrives as.

    The function takes the token; it takes the annotation as well when it
    declares a second parameter. A refusal is a ``ValueError`` (or an
    ``ArithmeticError``), which the converter turns into a usage error that
    names the input.
    """

    #: The type: the annotation itself, a subclass of it, or a subscript of it (``Literal[...]`` for ``Literal``).
    key: Any
    fn: Callable[..., Any]
    #: The JSON kind a value of this type arrives as; ``string``, which is a token, unless it says otherwise.
    json: str = "string"
    #: True when the conversion is asked before the ones registered before it.
    first: bool = False
    #: ``1`` when the function takes the token, ``2`` when it takes the annotation and the token.
    arity: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.json not in JSON_KINDS:
            raise TypeError(f"{callable_name(self.fn)}: json must be one of {', '.join(JSON_KINDS)}, not {self.json!r}")
        arity = _arity(self.fn)
        if arity == 0:
            raise TypeError(f"{callable_name(self.fn)} is not a conversion: it takes the token, or the annotation and the token")
        object.__setattr__(self, "arity", arity)

    def matches(self, annotation: Any) -> bool:
        """True when this conversion is for ``annotation``: the type itself, a subclass of it, or a subscript of it."""
        if annotation is self.key:
            return True
        if isinstance(annotation, type):
            return isinstance(self.key, type) and issubclass(annotation, self.key)
        return get_origin(annotation) is self.key

    def __call__(self, annotation: Any, raw: str) -> Any:
        """The value of ``annotation`` that the token ``raw`` says; a refusal is a ``ValueError``."""
        return self.fn(annotation, raw) if self.arity == 2 else self.fn(raw)

    def from_json(self, annotation: Any, value: Any) -> Any:
        """The value of ``annotation`` that the JSON value ``value`` says; a refusal is a ``ValueError``.

        A JSON string is a token. Any other JSON value is taken when it is of the
        kind the conversion declares: a boolean or a number as its token, a
        member of an enumeration or a ``Literal`` as itself. Anything else is
        refused.
        """
        kind = kind_of(value)
        if kind == "string":
            return self(annotation, value)
        if self.json == "enum":
            choices = list(choices_of(annotation) or ())
            if kind in ("boolean", "integer", "number") and any(_same(value, choice) for choice in choices):
                return annotation(value) if isinstance(annotation, type) else value
            raise ValueError(not_one_of(value, choices))
        if kind is not None and (kind == self.json or (self.json == "number" and kind == "integer")):
            if value is True:
                return self(annotation, "true")
            if value is False:
                return self(annotation, "false")
            return self(annotation, str(value))
        article = "an" if self.json[0] in "aeiou" else "a"
        raise ValueError(f"expected {article} {self.json}")


class Converter:
    """The conversions of a framework or an app: ``@converter(type)`` registers one.

    ``Converter()`` registers everything the converter of the framework has,
    the built-in conversions and every conversion declared so far;
    ``Converter(conversions)`` registers exactly what it is given. Either
    way, ``convert`` and ``convert_json`` convert what an input is
    annotated with, and turn a refusal into a usage error that names the
    input.
    """

    def __init__(self, conversions: Iterable[Conversion] | None = None) -> None:
        self._conversions: list[Conversion] = []
        if conversions is not None:
            self._extend(conversions)
        elif _default is not None:
            self._conversions = list(_default.conversions)

    def __call__(self, *keys: Any, first: bool = False, json: str = "string") -> Callable[[F], F]:
        """Register the decorated function as the conversion of every type of ``keys``: ``@converter(date)``.

        The function is given back unchanged, so its name still means what it
        says. ``first=True`` registers it before every conversion registered
        so far, which is what a type that one of them also matches needs.
        ``json`` is the JSON kind a value of the type arrives as: ``string``,
        which is a token, unless it says otherwise.
        """
        if not keys or (len(keys) == 1 and inspect.isfunction(keys[0])):
            raise TypeError("a conversion is registered for a type: @converter(type)")

        def register(fn: F) -> F:
            self._extend([Conversion(key, fn, json, first) for key in keys])
            return fn

        return register

    @property
    def conversions(self) -> tuple[Conversion, ...]:
        """The registered conversions, in the order they are asked."""
        return tuple(self._conversions)

    def _extend(self, conversions: Iterable[Conversion]) -> None:
        """Add conversions, in the order they are given; the ones that ask to be first go before all that is there."""
        entries = list(conversions)
        first = [entry for entry in entries if entry.first]
        if first:
            self._conversions[0:0] = first
        self._conversions.extend(entry for entry in entries if not entry.first)

    def unregister(self, target: Any) -> None:
        """Remove a conversion, every conversion of a function, or every conversion of a type; one that is not registered is not an error."""
        if isinstance(target, Conversion):
            self._conversions = [item for item in self._conversions if item is not target]
        elif any(item.key is target for item in self._conversions):
            self._conversions = [item for item in self._conversions if item.key is not target]
        elif callable(target):
            self._conversions = [item for item in self._conversions if item.fn is not target]

    def conversion_for(self, annotation: Any) -> Conversion | None:
        """The conversion of ``annotation``: the first registered one that is for it, else ``None``.

        ``Annotated`` and a single ``| None`` are stripped first, so a
        conversion is always asked about the type itself.
        """
        b = base(annotation)
        for conversion in self._conversions:
            if conversion.matches(b):
                return conversion
        return None

    def schema(self, annotation: Any) -> dict[str, Any]:
        """The JSON Schema fragment of an annotation: what a value of the type arrives as.

        The kind the conversion declares is the JSON Schema type; a sequence is
        an array of its items, a mapping an object, and a type no conversion is
        registered for is ``{}``.
        """
        b = base(annotation)
        if is_sequence(b):
            return {"type": "array", "items": self.schema(item_type(b))}
        if is_mapping(b) or b is dict:
            return {"type": "object"}
        conversion = self.conversion_for(b)
        if conversion is None:
            return {}
        if conversion.json == "enum":
            choices = choices_of(b)
            if choices is None:
                return {}
            schema: dict[str, Any] = {"enum": [choice if isinstance(choice, (str, int, float, bool)) else str(choice) for choice in choices]}
            if all(isinstance(choice, str) for choice in choices):
                schema["type"] = "string"
            return schema
        return {"type": conversion.json}

    def default_json(self, annotation: Any, value: Any) -> Any:
        """The default of an input as a JSON argument of its type: what a tool schema's ``default`` says.

        An enumeration member is its value; a type that arrives as a number is a
        number, a ``Decimal`` among them; a type that arrives as a string is the
        token that says it. Anything else is itself when JSON has it, else its
        ``repr``.
        """
        if value is None:
            return None
        if isinstance(value, enum.Enum):
            inner = value.value
            return inner if isinstance(inner, (bool, int, float, str)) else str(inner)
        b = base(annotation)
        if is_sequence(b) and instance_of(value, (list, tuple)):
            item = item_type(b)
            return [self.default_json(item, entry) for entry in cast("Sequence[Any]", value)]
        conversion = self.conversion_for(b)
        if conversion is not None:
            match conversion.json:
                case "number":
                    if isinstance(value, Decimal):
                        return int(value) if value == value.to_integral_value() else float(value)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        return value
                case "string":
                    return value if isinstance(value, str) else str(value)
                case "boolean" | "integer" if kind_of(value) == conversion.json:
                    return value
                case _:
                    pass  # an enumeration, or a kind of its own: the value as it is
        return value if isinstance(value, (bool, int, float, str)) else repr(value)

    def convert(
        self,
        ann: Any,
        raw: str,
        *,
        what: str,
        converter: Callable[[str], Any] | None = None,
        name: str = "",
    ) -> Any:
        """Convert one token to the value of an input: with the field's own ``converter`` when it has one.

        ``name`` is the input a refusal is reported against, when the caller is
        converting on behalf of one that ``what`` no longer names: the
        conversion of ``Secret`` converts the token for the type the secret
        wraps, and the refusal still has to say which input it was.
        """
        if converter is not None:
            return _own(converter, raw, what)
        b = base(ann)
        conversion = self.conversion_for(b)
        if conversion is None:
            return raw
        try:
            return conversion(b, raw)
        except (ValueError, ArithmeticError) as exc:
            raise UsageError(f"invalid value for {name or what}: {exc}") from None

    def convert_json(self, ann: Any, value: Any, *, what: str, converter: Callable[[str], Any] | None = None) -> Any:
        """Convert one JSON value (an MCP tool argument) to the value of an input.

        A sequence annotation is converted item by item; anything else is the
        conversion's, with the field's own ``converter`` applied to a string.
        """
        b = base(ann)
        try:
            if is_sequence(b):
                if not instance_of(value, list):
                    raise ValueError("expected a list")
                item = item_type(b)
                entries = cast("Sequence[Any]", value)
                return [self.convert_json(item, entry, what=what, converter=converter) for entry in entries]
            if converter is not None:
                if not isinstance(value, str):
                    raise ValueError("expected a string")
                return _own(converter, value, what)
            conversion = self.conversion_for(b)
            return value if conversion is None else conversion.from_json(b, value)
        except (ValueError, ArithmeticError) as exc:
            raise UsageError(f"invalid value for {what}: {exc}") from None


def kind_of(value: Any) -> str | None:
    """The JSON kind of a value; ``None`` for what JSON has no kind for."""
    match value:
        case None:
            return "null"
        case bool():
            return "boolean"
        case int():
            return "integer"
        case float():
            return "number"
        case str():
            return "string"
        case list():
            return "array"
        case dict():
            return "object"
        case _:
            return None


def not_one_of(value: Any, allowed: Sequence[Any]) -> str:
    """What to say about a value outside its choices: the list, and the one it nearly was.

    One wording for both paths -- a token from a command line and a JSON
    argument from an MCP call -- so a refused value reads the same either way.
    """
    close = near(str(value), [str(item) for item in allowed], cutoff=0.6)
    hint = f"; did you mean {close!r}?" if close is not None else ""
    return f"{value!r} is not one of {list(allowed)}{hint}"


def _same(value: Any, choice: Any) -> bool:
    """True when a JSON value is a choice: a boolean is not the number it equals."""
    return isinstance(value, bool) == isinstance(choice, bool) and value == choice


#: The converter of the framework, once it exists: what a conversion declared later is registered with.
_default: Converter | None = None

#: The converter every input is converted with: every conversion declared is registered with it.
converter: Converter = Converter()
_default = converter

# Declaring the built-in conversions is what registers them, so they are declared once the converter exists.
import_module(".builtins", __package__)


def _own(converter: Callable[[str], Any], raw: str, what: str) -> Any:
    """One raw value through a field's own converter; a refusal is a usage error."""
    try:
        return converter(raw)
    except (ValueError, ArithmeticError) as exc:
        raise UsageError(f"invalid value for {what}: {exc}") from None
