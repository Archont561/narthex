"""Reflection over annotations: what a type means to the parser, the prompts and the IR."""

from __future__ import annotations

import collections.abc as abc
import difflib
import enum
import types
import typing
from pathlib import PurePath
from typing import Any, Literal, get_args, get_origin

if typing.TYPE_CHECKING:
    from collections.abc import Callable, Sequence

SEQUENCE_ORIGINS = (list, set, frozenset, tuple, abc.Sequence, abc.Set, abc.Iterable)
STREAM_ORIGINS = (abc.Iterator, abc.Generator, abc.AsyncIterator, abc.AsyncGenerator)
MAPPING_ORIGINS = (dict, abc.Mapping, abc.MutableMapping)
BUILTIN_CONTAINERS = (list, tuple, set, frozenset, dict)


def instance_of(value: object, kind: type | tuple[type, ...]) -> bool:
    """``isinstance`` as a plain boolean.

    A type checker does not narrow ``value`` to ``kind`` with unknown type
    arguments, so what is known about the value is what ``cast`` says.
    """
    return isinstance(value, kind)


def strip_annotated(ann: Any) -> Any:
    """``Annotated[T, ...]`` -> ``T``."""
    while get_origin(ann) is typing.Annotated:
        ann = get_args(ann)[0]
    return ann


def base(ann: Any) -> Any:
    """Strip ``Annotated`` and a single ``| None``."""
    ann = strip_annotated(ann)
    if get_origin(ann) in (typing.Union, types.UnionType):
        rest = [arg for arg in get_args(ann) if arg is not type(None)]
        if len(rest) == 1:
            return base(rest[0])
    return ann


def is_sequence(ann: Any) -> bool:
    """True for ``list[T]``, ``set[T]``, ``tuple[T, ...]`` and their abstract forms."""
    return get_origin(base(ann)) in SEQUENCE_ORIGINS


def is_stream(ann: Any) -> bool:
    """True for an annotation that says a handler yields records: ``Iterator[T]``, ``AsyncIterator[T]``, a generator."""
    return get_origin(base(ann)) in STREAM_ORIGINS


def is_mapping(ann: Any) -> bool:
    """True for ``dict[K, V]``, ``Mapping[K, V]`` and their abstract forms."""
    return get_origin(base(ann)) in MAPPING_ORIGINS


def item_type(ann: Any) -> Any:
    """The element type of a sequence annotation, ``str`` when it has none."""
    args = get_args(base(ann))
    return args[0] if args else str


def choices_of(ann: Any) -> tuple[Any, ...] | None:
    """The allowed values of an ``Enum`` or ``Literal`` annotation, else ``None``."""
    b = base(ann)
    if isinstance(b, type) and issubclass(b, enum.Enum):
        return tuple(member.value for member in b)
    if get_origin(b) is Literal:
        return tuple(get_args(b))
    return None


def near(word: str, among: Sequence[str], *, cutoff: float = 0.75) -> str | None:
    """The one of ``among`` that ``word`` was probably meant to be, or ``None`` when none is close.

    The rule is the one the root flags use for a misspelled option, so a typo is
    answered the same way wherever it is made: a mistyped option, command, or
    value all come back with the same kind of suggestion.
    """
    close = difflib.get_close_matches(word, list(among), n=1, cutoff=cutoff)
    return close[0] if close else None


def is_path(ann: Any) -> bool:
    """True for ``Path``, ``PurePath`` and their subclasses, alone or as the items of a sequence."""
    b = base(ann)
    if is_sequence(b):
        b = base(item_type(b))
    return isinstance(b, type) and issubclass(b, PurePath)


def is_context(ann: Any) -> bool:
    """True for an annotation that asks for the application context: the class or a subscript of it.

    The context class marks itself with ``__narthex_context__``; core reads the
    mark and never imports the class.
    """
    origin = get_origin(ann)
    if origin is not None:
        ann = origin
    return isinstance(ann, type) and getattr(ann, "__narthex_context__", False) is True


def is_plan(ann: Any) -> bool:
    """True for an annotation that asks for the invocation's plan: the class or a subscript of it.

    The plan class marks itself with ``__narthex_plan__``; core reads the
    mark and never imports the class.
    """
    origin = get_origin(ann)
    if origin is not None:
        ann = origin
    return isinstance(ann, type) and getattr(ann, "__narthex_plan__", False) is True


def shape_key(shape: Any) -> Any:
    """The registry key of a renderer shape: the class itself, ``("seq", item)`` or ``("map", key, value)``."""
    origin = get_origin(shape)
    if origin in SEQUENCE_ORIGINS:
        args = get_args(shape)
        return ("seq", args[0] if args else None)
    if origin in MAPPING_ORIGINS:
        args = get_args(shape)
        return ("map", args[0], args[1] if len(args) > 1 else None)
    if isinstance(shape, type):
        return shape
    return None


def hints_of(fn: Callable[..., Any]) -> dict[str, Any] | None:
    """The resolved annotations of ``fn``, or ``None`` when they cannot be resolved."""
    try:
        return typing.get_type_hints(fn, include_extras=True)
    except Exception:
        return None


def callable_name(fn: Callable[..., Any]) -> str:
    """The name of a callable for a diagnostic, or its representation when unnamed."""
    return str(getattr(fn, "__name__", repr(fn)))


def type_name(ann: Any) -> str:
    """A short, readable name for an annotation, for help, the skill document and the IR."""
    ann = strip_annotated(ann)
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


def qualnames_of(ann: Any) -> list[str]:
    """Every class a return annotation names, as its import path: ``invoice.models.Invoice``.

    ``type_name`` writes a short name because a help screen has no room for a module
    path, and that is the right name everywhere a person reads it. It is the wrong name
    in one place: a manifest is read by processes that have never imported the app --
    a client generator, a language server, a consumer of a checked-in ``narthex.json``
    -- and there ``Invoice`` names nothing at all.

    So the return carries both, and this is the qualified half. Order follows the
    annotation as it is written, so ``dict[str, Invoice]`` is ``["...Invoice"]`` and
    ``Invoice | None`` is likewise one entry, and nothing here has to be parsed back.

    ``str``, ``int``, ``list`` and the other builtins are *not* named: they need no
    import, and a generator that emitted one would write an import Python does not
    have. A class defined inside a function has a ``__qualname__`` that cannot be
    imported (``outer.<locals>.Inner``), so it is named too, with its angle brackets,
    and the generator is the thing that decides to give up on it -- deciding here would
    throw away the only evidence that it was a class.
    """
    ann = strip_annotated(ann)
    if ann is None or ann is type(None) or ann is Any:
        return []
    if isinstance(ann, type):
        module = getattr(ann, "__module__", None)
        if not module or getattr(ann, "__module__", "") == "builtins":
            return []
        return [f"{module}.{ann.__qualname__}"]
    origin = get_origin(ann)
    if origin is Literal:
        return []
    found: list[str] = []
    for arg in get_args(ann):
        for name in qualnames_of(arg):
            if name not in found:
                found.append(name)
    return found
