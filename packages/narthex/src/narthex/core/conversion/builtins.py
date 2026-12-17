"""The built-in conversions: how each family of types takes a value.

Each conversion is a function registered for a type with the converter of the
framework, ``@converter(type)``; the order they are declared in is the order
they are looked up in, so an ``IntEnum`` is an enumeration before it is an
integer.

A type no conversion is registered for passes through as it is: that is what
an annotation the framework does not know is for. A conversion of your own is
declared the same way, wherever your app is imported.
"""

from __future__ import annotations

import enum
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from typing import Any, Literal, get_args

from ..reflect import choices_of
from .converter import converter, not_one_of

#: The words a token says ``True`` with; ``FALSE`` is their opposites.
TRUE = ("true", "1", "yes", "on")
FALSE = ("false", "0", "no", "off")


@converter(bool, json="boolean")
def boolean(raw: str) -> bool:
    """``bool``: ``true``, ``1``, ``yes`` and ``on`` are true, their opposites false."""
    low = raw.strip().lower()
    if low in TRUE:
        return True
    if low in FALSE:
        return False
    raise ValueError(f"{raw!r} is not a boolean")


@converter(enum.Enum, json="enum")
def enumeration(annotation: Any, raw: str) -> Any:
    """An ``Enum``: the member whose value is the token."""
    try:
        return annotation(raw)
    except ValueError:
        raise ValueError(not_one_of(raw, choices_of(annotation) or ())) from None


@converter(Literal, json="enum")
def choice(annotation: Any, raw: str) -> Any:
    """A ``Literal``: one of its values, as text."""
    if raw not in get_args(annotation):
        raise ValueError(not_one_of(raw, get_args(annotation)))
    return raw


@converter(int, json="integer")
def integer(raw: str) -> int:
    """``int``: what ``int()`` makes of the token."""
    return int(raw)


@converter(float, json="number")
def real(raw: str) -> float:
    """``float``: what ``float()`` makes of the token."""
    return float(raw)


@converter(Decimal, json="number")
def decimal(raw: str) -> Decimal:
    """``Decimal``: exactly what the token says."""
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"{raw!r} is not a number") from None


@converter(str)
def text(raw: str) -> str:
    """``str``: the token as it is."""
    return raw


@converter(PurePath)
def path(annotation: Any, raw: str) -> Any:
    """A ``PurePath`` and its subclasses, ``Path`` among them: the token as a path."""
    return annotation(raw)


@converter(datetime, json="string")
def datetime_from_token(raw: str) -> datetime:
    """``datetime``: an ISO date and time, ``2026-12-03T09:30``; a trailing ``Z`` is UTC."""
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"{raw!r} is not a date and time; write one as YYYY-MM-DDTHH:MM") from None


@converter(date, json="string")
def date_from_token(raw: str) -> date:
    """``date``: an ISO date, ``2026-12-03``. What it cannot read is refused, not passed on as a string."""
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"{raw!r} is not a date; write one as YYYY-MM-DD") from None


@converter(time, json="string")
def time_from_token(raw: str) -> time:
    """``time``: an ISO time, ``09:30``."""
    try:
        return time.fromisoformat(raw)
    except ValueError:
        raise ValueError(f"{raw!r} is not a time; write one as HH:MM") from None
