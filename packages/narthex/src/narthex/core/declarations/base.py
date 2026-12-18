"""The base every declaration is built on, and the protocols the framework needs of one.

An app declares *shapes*: an input, a dependency, a return, a command, a hook, a
renderer, a setting, a group, an app. Whatever the shape, it answers the same
questions, so that the code around it never needs to know which one it has:
``problems()`` (``Validatable``), ``to_ir()`` (``IrSerializable``) and
``lint()`` (``Lintable``).

``Shape`` is the base every shape is built on and answers all three;
``Declaration`` is the base of the shapes that are a function: a command, a
hook, a dependency or a renderer. A ``Problem`` stops an
app from building, a ``Finding`` is what a lint rule
reports, and a ``RuleSet`` (``narthex.core.rules``)
is the rules a linter applies.

The protocols are ports: a port names what the framework needs of something,
not what it is. Nothing here imports the modules that implement them at run
time, so any module can import a port without creating a cycle.

The IR JSON is versioned: ``IR_VERSION`` is what this package writes and
what its readers require. Only that exact version is accepted; there is no
migration or compatibility path for another or unversioned format.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Protocol,
    cast,
)

from ..problems import Finding, LintAt, Problem
from ..reflect import base, hints_of, instance_of, is_stream, item_type, qualnames_of, type_name
from ..source import Facts
from .field import UNSET

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from ..rules import RuleSet
    from .group import CommandGroup


class Validatable(Protocol):
    """A shape that can say what stops it from being declared."""

    def problems(self) -> list[Problem]:
        """What stops this shape from being declared."""
        ...


class IrSerializable(Protocol):
    """A shape that can describe itself as IR JSON."""

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """This shape as IR JSON; ``base`` makes file names relative to it and ``source`` adds the source."""
        ...


class Lintable(Protocol):
    """A shape that can be linted."""

    def lint(self, rules: RuleSet, at: LintAt) -> list[Finding]:
        """What the rules find in this shape, located at ``at``."""
        ...


class Registrable(Protocol):
    """A shape that can register itself in a group."""

    def register(self, group: CommandGroup[Any]) -> None:
        """Declare this shape under ``group``."""
        ...


#: The version of the IR JSON this package writes.
IR_VERSION = 1


def plain(value: Any) -> Any:
    """A JSON-safe form of a default or a choice: the value itself when it is simple, else its ``repr``."""
    if value is UNSET:
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if instance_of(value, (list, tuple)):
        return [plain(entry) for entry in cast("Sequence[Any]", value)]
    return repr(value)


class Shape(Validatable, IrSerializable, Lintable):
    """One thing an app declares. A subclass says what it is (``kind``) and what is its own (``fields``)."""

    kind: ClassVar[str]
    name: str
    #: Where a function declaration is declared; ``None`` for a shape that is not a function.
    facts: Facts | None = None

    def problem(self, message: str) -> Problem:
        """One problem of this shape, located at its source when it has one."""
        facts = self.facts
        if facts is None:
            return Problem(message)
        return Problem(message, (), facts.file, facts.line)

    def problems(self) -> list[Problem]:
        """What stops this shape from being declared; nothing for most shapes."""
        return []

    def fields(self) -> dict[str, Any]:
        """The IR fields that are this shape's own."""
        return {}

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The shape as IR fields: its kind, its name and what is its own."""
        return {"kind": self.kind, "name": self.name, **self.fields()}

    def lint(self, rules: RuleSet, at: LintAt) -> list[Finding]:
        """What the rules find wrong with this shape."""
        return rules.check(self, at)


class Declaration(Shape):
    """A shape that is a function: a command, a hook, a dependency.

    Reflection happens once, here: the function's annotations, its signature
    and where it is are read when it is declared, and shared by everything
    that asks the shape a question.
    """

    def __init__(self, fn: Callable[..., Any], *, name: str | None = None) -> None:
        self.fn = fn
        self.name = name if name is not None else str(getattr(fn, "__name__", repr(fn)))
        self.facts = Facts(fn)
        # A dependency may be a class: it declares its inputs on ``__init__`` (its body
        # holds attributes, not parameters) and provides an instance of itself.
        source = fn.__init__ if inspect.isclass(fn) else fn
        self.hints: dict[str, Any] | None = hints_of(source)
        # Declared before the attempt: an annotation inside the `try` is read by a
        # checker as the type of the first assignment, and `Signature | None` then
        # collapses to `Signature`, which makes the failure branch dead code to it.
        self.signature: inspect.Signature | None = None
        self.signature_error: str | None = None
        try:
            self.signature = inspect.signature(fn)
        except (TypeError, ValueError) as exc:
            self.signature_error = str(exc)
        self.returns = Return(fn) if inspect.isclass(fn) else Return.of(self.hints)

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """This shape as IR JSON: what it is, where it is declared, and the fields of its kind."""
        facts = self.facts
        return {
            "kind": self.kind,
            "name": self.name,
            **(facts.to_ir(base=base, source=source) if facts is not None else {}),
            "returns": self.returns.to_ir(),
            **self.fields(),
        }


@dataclass(frozen=True)
class Return(Shape):
    """What a declared function returns: its annotation, and what the engine makes of it."""

    kind: ClassVar[str] = "return"
    annotation: Any = None

    @classmethod
    def of(cls, hints: Mapping[str, Any] | None) -> Return:
        """The return of a function whose annotations are ``hints``; ``None`` when it returns nothing."""
        annotation = (hints or {}).get("return")
        return cls(None if annotation is type(None) else annotation)

    @property
    def type_name(self) -> str:
        """The annotation as it is written: ``str``, ``list[Invoice]``, ``None``."""
        return type_name(self.annotation)

    @property
    def is_stream(self) -> bool:
        """True for an annotation that says a handler yields records: ``Iterator[X]`` or ``AsyncIterator[X]``."""
        return self.annotation is not None and is_stream(self.annotation)

    @property
    def record(self) -> Any:
        """The shape of one record: ``X`` for ``Iterator[X]``, else the annotation itself."""
        if not self.is_stream:
            return self.annotation
        return item_type(base(self.annotation))

    def problems(self) -> list[Problem]:
        """Nothing: a stream is a handler that yields, and each yield is written as it is produced."""
        return []

    @property
    def qualnames(self) -> list[str]:
        """The classes the annotation names, by import path -- what a process without the app needs.

        Empty for a primitive and for a container of primitives: nothing has to be
        imported to read ``str`` or ``list[str]``.
        """
        return qualnames_of(self.annotation)

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The return as IR JSON: its kind, the annotation as it is written, and what to import.

        ``type`` is the short name for a person reading help; ``qualnames`` is the same
        annotation as import paths, for a reader that has never imported the app. Both,
        because they are the same fact said for two audiences and neither can be
        derived from the other without the app loaded.
        """
        return {
            "kind": self.kind,
            "type": None if self.annotation is None else self.type_name,
            "qualnames": self.qualnames,
        }
