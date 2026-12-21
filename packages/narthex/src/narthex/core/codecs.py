"""Codecs: what a value looks like as text, as JSON and in a config file.

A codec is a function registered for a type with ``codec``, the codecs of
the framework::

    from narthex import codec

    @codec(Money)
    def money_text(value: Money) -> str:
        return f"${value.amount}"

    @codec.json(Money)
    def money_json(value: Money) -> Any:
        return value.amount

The decorator registers the function at once and gives it back unchanged, so
by the time an app runs, every codec its modules declare is registered. A text
codec and a config-file codec take the value; a JSON codec takes the value, and
may declare where the value is (``path``) and the encoder (``encode``) as
well, which is what a codec that writes another value needs::

    @codec.json(enum.Enum)
    def enum_json(value: enum.Enum, path: str, encode: Encode) -> Any:
        return encode(value.value, path)

The registry is keyed by the value itself, not by an annotation: a codec is
for a value of its type and of every subclass of it. The order they are
declared in is the order they are asked in, so a ``bool`` is a boolean before
it is an integer and an enumeration before it is a string.

What no codec is declared for is asked of the *default* codecs, which every
declared codec comes before: a dataclass or a ``NamedTuple`` is an object of
its fields, a mapping an object, a list, tuple or set an array, an object with
a ``__json__()`` method what the method returns, and a pydantic model what
``model_dump`` returns. Each walks what it holds and asks the registry for
every item, so a codec declared for a type applies wherever a value of it is
found, at any depth. An app adds a default of its own with
``@codec.default("json", ...)``, which is how the framework's are registered.

A type neither a codec nor a default is registered for has no form of that
kind: no text (the value is a container or an object), no JSON (a
``NoCodec``) and no config-file text.
"""

from __future__ import annotations

import dataclasses
import enum
import inspect
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import PurePath
from typing import Any, TypeVar, cast
from uuid import UUID

from .errors import OutputError
from .reflect import callable_name

F = TypeVar("F", bound=Callable[..., Any])

#: What a JSON codec is given to write another value with: ``encode(value, path)``.
Encode = Callable[[Any, str], Any]

#: The forms a codec can be registered for.
FORMS = ("text", "json", "toml")


class NoCodec(OutputError):
    """What ``Codecs.json_of`` raises for a value no JSON codec is registered for: its type and where it is."""

    def __init__(self, name: str, path: str) -> None:
        super().__init__(
            f"cannot encode {name} at {path}: no JSON codec is registered for {name}",
            hint=f"register one with @codec.json({name})",
        )
        #: The name of the type no codec is registered for.
        self.name = name
        #: Where the value is: ``$``, ``$.items[2].name``.
        self.path = path


def _takes(fn: Callable[..., Any]) -> int:
    """How a codec is called: ``1`` for the value, ``2`` for the place as well, ``3`` for the encoder as well, ``0`` when it is none of them.

    A parameter with a default is not one that is given.
    """
    try:
        parameters = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return 1  # a callable that does not say what it takes is given the value
    positional = [item for item in parameters if item.kind in (item.POSITIONAL_ONLY, item.POSITIONAL_OR_KEYWORD)]
    required = [item for item in positional if item.default is item.empty]
    if len(required) > 3:
        return 0
    if len(required) >= 2:
        return len(required)
    return 1 if positional or any(item.kind is item.VAR_POSITIONAL for item in parameters) else 0


@dataclass(frozen=True)
class Codec:
    """One form of a value: the types it is registered for, the function, and how it is called."""

    keys: tuple[type, ...]
    fn: Callable[..., Any]
    #: ``1`` for ``fn(value)``, ``2`` for ``fn(value, path)``, ``3`` for ``fn(value, path, encode)``.
    takes: int = 1
    #: What else the codec is for, when its types do not say it: a family no class stands for, such as dataclasses.
    when: Callable[[Any], bool] | None = None

    def matches(self, value: Any) -> bool:
        """True when this codec is for ``value``: a value of one of the types, or of a subclass of one, or what ``when`` takes."""
        return isinstance(value, self.keys) or (self.when is not None and self.when(value))

    def __call__(self, value: Any, path: str = "", encode: Encode | None = None) -> Any:
        """The form of ``value`` this codec writes."""
        if self.takes == 1:
            return self.fn(value)
        if self.takes == 2:
            return self.fn(value, path)
        if encode is None:
            raise RuntimeError("a JSON codec that takes an encoder needs one")
        return self.fn(value, path, encode)


class Codecs:
    """The codecs of a framework or an app: ``@codec(type)`` registers the text form of a type, ``@codec.json(type)`` its
    JSON form, ``@codec.toml(type)`` its config-file form."""

    def __init__(self) -> None:
        self._forms: dict[str, list[Codec]] = {form: [] for form in FORMS}
        self._defaults: dict[str, list[Codec]] = {form: [] for form in FORMS}

    def __call__(self, *keys: Any) -> Callable[[F], F]:
        """Register the decorated function as the text form of every type of ``keys``: ``@codec(Money)``."""
        return self._register("text", keys)

    def json(self, *keys: Any) -> Callable[[F], F]:
        """Register the decorated function as the JSON form of every type of ``keys``: ``@codec.json(Money)``."""
        return self._register("json", keys)

    def toml(self, *keys: Any) -> Callable[[F], F]:
        """Register the decorated function as the config-file form of every type of ``keys``: ``@codec.toml(Money)``."""
        return self._register("toml", keys)

    def _register(self, form: str, keys: tuple[Any, ...]) -> Callable[[F], F]:
        if not keys or (len(keys) == 1 and inspect.isfunction(keys[0])):
            raise TypeError("a codec is registered for a type: @codec(type)")
        return self._add(self._forms[form], form, keys)

    def default(self, form: str, *keys: Any, when: Callable[[Any], bool] | None = None) -> Callable[[F], F]:
        """Register the decorated function as a default form: asked only when no declared codec is for the value.

        ``when`` is what else the default is for, when its types do not say
        it: a family no class stands for, as in
        ``@codec.default("json", when=is_attrs)``. A default stays: it is
        what a value is written as when nothing is declared for it.
        """
        return self._add(self._defaults[form], form, keys, when)

    @staticmethod
    def _add(table: list[Codec], form: str, keys: tuple[Any, ...], when: Callable[[Any], bool] | None = None) -> Callable[[F], F]:
        most = 3 if form == "json" else 1

        def register(fn: F) -> F:
            takes = _takes(fn)
            if takes == 0 or takes > most:
                what = "it takes the value, and may take where it is and the encoder" if form == "json" else "it takes the value"
                raise TypeError(f"{callable_name(fn)} is not a {form} codec: {what}")
            table.append(Codec(cast("tuple[type, ...]", keys), fn, takes, when))
            return fn

        return register

    def registered(self, form: str) -> tuple[Codec, ...]:
        """The declared codecs of one form, in the order they are asked."""
        return tuple(self._forms[form])

    def defaults(self, form: str) -> tuple[Codec, ...]:
        """The default codecs of one form, in the order they are asked: what a value is written as when nothing is declared for it."""
        return tuple(self._defaults[form])

    def unregister(self, target: Any) -> None:
        """Remove a declared codec, every declared codec of a function, or every declared codec of a type; one that is not registered is not an error.

        The default codecs stay: a declared codec comes before them.
        """
        for form, codecs in self._forms.items():
            if isinstance(target, Codec):
                self._forms[form] = [item for item in codecs if item is not target]
            elif any(target in item.keys for item in codecs):
                self._forms[form] = [item for item in codecs if target not in item.keys]
            elif callable(target):
                self._forms[form] = [item for item in codecs if item.fn is not target]

    def _codec_for(self, form: str, value: Any) -> Codec | None:
        """The codec of ``form`` for ``value``: the first declared one, else the first default; ``None`` when there is neither."""
        for codec in (*self._forms[form], *self._defaults[form]):
            if codec.matches(value):
                return codec
        return None

    def text_of(self, value: Any) -> str | None:
        """The text of a value, or ``None`` when no text form is registered for it."""
        codec = self._codec_for("text", value)
        if codec is None:
            return None
        text = codec(value)
        return text if isinstance(text, str) else None

    def json_of(self, value: Any, path: str = "$", encode: Encode | None = None) -> Any:
        """The JSON form of a value: what a declared JSON codec writes, else what a default one writes; ``NoCodec`` when there is neither.

        ``path`` is where the value is, which a refusal names. ``encode`` is
        what a codec writes another value with, ``encode(value, path)``; it is
        this method itself when it is not given.
        """
        codec = self._codec_for("json", value)
        if codec is None:
            raise NoCodec(type(value).__name__, path)
        return codec(value, path, self.json_of if encode is None else encode)

    def toml_of(self, value: Any) -> str | None:
        """The text of a value in a config file, or ``None`` when no config-file form is registered for it."""
        codec = self._codec_for("toml", value)
        if codec is None:
            return None
        text = codec(value)
        return text if isinstance(text, str) else None


#: The codecs every value is written with: every codec declared is registered with them.
codec: Codecs = Codecs()


# ------------------------------------------------------------------ text


@codec(type(None))
def null_text(value: None) -> str:
    """``None``: ``null``."""
    return "null"


@codec(bool)
def bool_text(value: bool) -> str:
    """A boolean: ``true`` or ``false``."""
    return "true" if value else "false"


@codec(enum.Enum)
def enum_text(value: enum.Enum) -> str | None:
    """An enumeration: the text of its value."""
    return codec.text_of(value.value)


@codec(int, float, Decimal)
def number_text(value: int | float | Decimal) -> str:
    """A number: what ``str`` makes of it."""
    return str(value)


@codec(str)
def str_text(value: str) -> str:
    """A string: itself."""
    return value


def _iso(value: datetime | date | time) -> str:
    """The ISO 8601 form of a moment: RFC 3339, with ``Z`` for UTC (decision-10)."""
    text = value.isoformat()
    offset = value.utcoffset() if isinstance(value, (datetime, time)) else None
    if offset == timedelta(0) and text.endswith("+00:00"):
        return text[:-6] + "Z"
    return text


@codec(datetime, date, time)
def moment_text(value: datetime | date | time) -> str:
    """A date, a time or a datetime: ISO 8601, RFC 3339 with ``Z`` for UTC."""
    return _iso(value)


@codec(PurePath, UUID)
def name_text(value: PurePath | UUID) -> str:
    """A path or a UUID: what ``str`` makes of it."""
    return str(value)


@codec(bytes)
def bytes_text(value: bytes) -> str:
    """``bytes``: what it decodes to, with what cannot be decoded replaced."""
    return value.decode("utf-8", "replace")


# ------------------------------------------------------------------ JSON


@codec.json(type(None))
def null_json(value: None) -> Any:
    """``None``: ``null``."""
    return None


@codec.json(bool)
def bool_json(value: bool) -> Any:
    """A boolean: itself."""
    return value


@codec.json(enum.Enum)
def enum_json(value: enum.Enum, path: str, encode: Encode) -> Any:
    """An enumeration: its value, encoded."""
    return encode(value.value, path)


@codec.json(int)
def int_json(value: int) -> Any:
    """An integer: itself."""
    return value


@codec.json(float)
def real_json(value: float, path: str) -> Any:
    """A float; ``NaN`` and the infinities are not numbers JSON has."""
    if math.isnan(value) or math.isinf(value):
        raise OutputError(f"cannot encode {value} at {path}: JSON has no such number")
    return value


@codec.json(Decimal)
def decimal_json(value: Decimal) -> Any:
    """A ``Decimal``: its text, which is exact."""
    return str(value)


@codec.json(str)
def str_json(value: str) -> Any:
    """A string: itself."""
    return value


@codec.json(datetime, date, time)
def moment_json(value: datetime | date | time) -> Any:
    """A date, a time or a datetime: ISO 8601, RFC 3339 with ``Z`` for UTC."""
    return _iso(value)


@codec.json(PurePath, UUID)
def name_json(value: PurePath | UUID) -> Any:
    """A path or a UUID: what ``str`` makes of it."""
    return str(value)


# ------------------------------------------------------------ config file


def _quoted(text: str) -> str:
    """``text`` as a quoted string of a config file: what JSON quotes, with DEL escaped, which TOML asks for."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


@codec.toml(bool)
def bool_toml(value: bool) -> str:
    """A boolean: ``true`` or ``false``."""
    return "true" if value else "false"


@codec.toml(enum.Enum)
def enum_toml(value: enum.Enum) -> str | None:
    """An enumeration: its value, as a config file writes it."""
    return codec.toml_of(value.value)


@codec.toml(int, float)
def number_toml(value: int | float) -> str:
    """A number: what ``repr`` makes of it."""
    return repr(value)


@codec.toml(Decimal)
def decimal_toml(value: Decimal) -> str:
    """A ``Decimal``: what it says, which a config file reads back as a number; not a number as text when it is not finite."""
    return str(value) if value.is_finite() else _quoted(str(value))


@codec.toml(str)
def str_toml(value: str) -> str:
    """A string: quoted."""
    return _quoted(value)


@codec.toml(datetime, date, time)
def moment_toml(value: datetime | date | time) -> str:
    """A date, a time or a datetime: ISO 8601 with ``Z`` for UTC, quoted, which is what the conversion of the type takes."""
    return _quoted(_iso(value))


@codec.toml(PurePath, UUID)
def name_toml(value: PurePath | UUID) -> str:
    """A path or a UUID: what ``str`` makes of it, quoted."""
    return _quoted(str(value))


# ------------------------------------------------------------ JSON by default


def _is_dataclass(value: Any) -> bool:
    """True for an instance of a dataclass, not for the class itself."""
    return dataclasses.is_dataclass(value) and not isinstance(value, type)


def _is_namedtuple(value: Any) -> bool:
    """True for a ``NamedTuple`` instance, not merely for a tuple."""
    return isinstance(value, tuple) and isinstance(getattr(type(value), "_fields", None), tuple)


def _has_method(name: str) -> Callable[[Any], bool]:
    """A predicate for the objects that have a callable attribute ``name``."""

    def has(value: Any) -> bool:
        return callable(getattr(value, name, None))

    return has


@codec.default("json", when=_is_dataclass)
def dataclass_json(value: Any, path: str, encode: Encode) -> Any:
    """A dataclass: an object of its fields, each written by the registry."""
    return {f.name: encode(getattr(value, f.name), f"{path}.{f.name}") for f in dataclasses.fields(value)}


@codec.default("json", Mapping)
def mapping_json(value: Mapping[object, Any], path: str, encode: Encode) -> Any:
    """A mapping: an object; a key is text, or an integer that is not a boolean, which becomes text."""
    out: dict[str, Any] = {}
    for key, item in value.items():
        match key:
            case str():
                name = key
            case int() if not isinstance(key, bool):
                name = str(key)
            case _:
                raise OutputError(f"cannot encode a {type(key).__name__} key at {path}")
        out[name] = encode(item, f"{path}.{name}")
    return out


@codec.default("json", when=_is_namedtuple)
def namedtuple_json(value: Any, path: str, encode: Encode) -> Any:
    """A ``NamedTuple``: an object of its fields, each written by the registry."""
    return {name: encode(getattr(value, name), f"{path}.{name}") for name in value._fields}


@codec.default("json", list, tuple, set, frozenset)
def sequence_json(value: list[Any] | tuple[Any, ...] | set[Any] | frozenset[Any], path: str, encode: Encode) -> Any:
    """A list, a tuple, a set or a frozenset: an array of its items, each written by the registry."""
    return [encode(item, f"{path}[{index}]") for index, item in enumerate(value)]


@codec.default("json", when=_has_method("__json__"))
def method_json(value: Any, path: str, encode: Encode) -> Any:
    """An object with a ``__json__()`` method: what the method returns, written by the registry."""
    to_json: Callable[[], Any] = value.__json__
    return encode(to_json(), path)


@codec.default("json", when=_has_method("model_dump"))
def pydantic_json(value: Any, path: str, encode: Encode) -> Any:
    """A pydantic model: what ``model_dump`` returns, in its JSON mode when it takes one, written by the registry."""
    model_dump: Callable[..., Any] = value.model_dump
    try:
        dumped = model_dump(mode="json")
    except TypeError:
        dumped = model_dump()
    return encode(dumped, path)
