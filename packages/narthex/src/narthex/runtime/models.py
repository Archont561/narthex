"""The records of the runtime: what the tokens resolved and parsed to, and what the host is asked.

None of them does anything: they are what one part of the runtime hands to the next.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from ..core.declarations.field import UNSET

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from ..core.declarations.command import Input
    from ..core.tree import Node


PromptKind = Literal["text", "confirm", "select", "checkbox", "password", "lines"]


ProgressKind = Literal["start", "advance", "label", "stop"]


@dataclass(frozen=True)
class Options:
    """The root flags of one invocation."""

    json: bool = False
    dry_run: bool = False
    no_input: bool = False
    yes: bool = False
    debug: bool = False
    no_color: bool = False
    table: bool = False
    overrides: Mapping[str, str] = field(default_factory=dict[str, str])


@dataclass(frozen=True)
class PromptSpec:
    """One question the engine needs answered: a missing required input or an ``ask``."""

    label: str
    kind: PromptKind
    what: str
    choices: tuple[Any, ...] | None = None
    default: Any = UNSET
    type: Any = str
    secret: bool = False
    convert: Callable[[str], Any] | None = None
    validate: Callable[[Any], Any] | None = None


@dataclass(frozen=True)
class ProgressEvent:
    """One change to the progress line: ``start``, ``advance``, ``label`` or ``stop``."""

    kind: ProgressKind
    amount: int = 0
    text: str | None = None
    total: int | None = None


@dataclass(frozen=True)
class Resolved:
    """What the tokens name: the node, the tokens left for its own command, and whether help was asked for."""

    node: Node
    tokens: list[str]
    help: bool


@dataclass(frozen=True)
class Parsed:
    """The converted values of the inputs that were given, and the root flags."""

    values: dict[str, Any]
    options: Options


CursorKind = Literal["name", "flag", "value", "none"]


@dataclass(frozen=True)
class Cursor:
    """Where a half-typed line stands: what the word being typed is, and how much of it is typed.

    ``name``: a command or sub-app name under ``node``. ``flag``: a flag of
    the node's command or a root flag. ``value``: the value of ``input``,
    spelled after ``flag`` when it is written ``--flag=value``. ``none``: a
    word that completes nothing, because the line is one the parser refuses or
    the word is the value of a root flag.
    """

    kind: CursorKind
    node: Node
    prefix: str = ""
    input: Input | None = None
    flag: str | None = None
