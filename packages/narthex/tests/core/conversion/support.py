"""What the conversion tests share: the types a conversion is asked for, and the conversions of their own."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

from narthex import converter
from narthex.core.conversion.builtins import (
    boolean,
    choice,
    date_from_token,
    datetime_from_token,
    decimal,
    enumeration,
    integer,
    path,
    real,
    text,
    time_from_token,
)
from narthex.core.secret import secret_conversion

if TYPE_CHECKING:
    from collections.abc import Callable

#: The built-in conversions, in the order they are declared, which is the order they are asked in.
#: Every conversion the framework registers, in the order it is asked: ``Secret`` first, at its own declaration.
BUILTIN = (
    secret_conversion,
    boolean,
    enumeration,
    choice,
    integer,
    real,
    decimal,
    text,
    path,
    datetime_from_token,
    date_from_token,
    time_from_token,
)


class State(enum.Enum):
    """An enumeration of strings."""

    draft = "draft"
    open = "open"
    paid = "paid"


class Level(enum.IntEnum):
    """An enumeration of integers: an enumeration before it is an integer."""

    low = 1
    high = 2


@dataclass
class Money:
    """A type no conversion is registered for: what it is annotated with passes through."""

    amount: str


@dataclass
class Cents(Money):
    """A member of a family of types."""


@dataclass(frozen=True)
class Temperature:
    """A type of one's own that arrives as a JSON number."""

    celsius: float


def nothing() -> None:
    """A conversion that takes nothing at all."""
    return None


def three(annotation: Any, raw: str, extra: Any) -> Any:
    """A conversion that takes more than a conversion may."""
    return raw


def date_conversion() -> Callable[[str], date]:
    """A conversion for ``date``, declared here: declaring it is what registers it with the converter."""

    @converter(date, first=True)
    def date_from_token(raw: str) -> date:
        return date.fromisoformat(raw)

    return date_from_token


def money_conversion() -> Callable[[str], Money]:
    """A conversion for ``Money``: the type no conversion is registered for until one is."""

    @converter(Money, json="string")
    def money_from_token(raw: str) -> Money:
        return Money(raw)

    return money_from_token
