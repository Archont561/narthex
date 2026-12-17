"""What is wrong: what stops an app from building, what a lint rule reports, and where a shape is linted.

A ``Problem`` stops an app from building, a ``Finding`` is what a lint
rule reports, and ``LintAt`` is where a shape is linted. None of them
declares anything: the shapes that do are in ``narthex.core.declarations``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, cast

from .reflect import instance_of
from .source import Source, relative

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from .declarations.base import Shape


@dataclass(frozen=True)
class Problem:
    """One thing that stops an app from building: a shape declared in a way it cannot be.

    ``path`` is where the problem is, as it is typed. A shape reports what is
    wrong with itself with no path; whoever places the shape gives it one.
    """

    message: str
    path: tuple[str, ...] = ()
    file: str | None = None
    line: int | None = None

    @property
    def where(self) -> str:
        """The command path the problem was found at, as it is typed."""
        return " ".join(self.path)

    @property
    def location(self) -> str | None:
        """``file:line`` of the problem, when that is known."""
        if self.file is None or self.line is None:
            return None
        return f"{self.file}:{self.line}"

    def at(self, path: tuple[str, ...]) -> Problem:
        """The same problem, found at ``path``."""
        return replace(self, path=path)

    def under(self, path: tuple[str, ...]) -> Problem:
        """The same problem, in a shape declared under ``path``."""
        return replace(self, path=(*path, *self.path))

    def to_ir(self, *, base: Path | None = None) -> dict[str, Any]:
        """The problem as IR fields."""
        out: dict[str, Any] = {"kind": "problem", "path": list(self.path), "message": self.message}
        file = relative(self.file, base)
        if file is not None:
            out["file"] = file
        if self.line is not None:
            out["line"] = self.line
        return out

    @classmethod
    def from_ir(cls, data: Mapping[str, Any]) -> Problem:
        """The problem an IR document holds."""
        path = data.get("path")
        parts = cast("list[Any]", path) if instance_of(path, list) else []
        return cls(
            str(data.get("message", "")),
            tuple(str(part) for part in parts),
            data.get("file") if isinstance(data.get("file"), str) else None,
            data.get("line") if isinstance(data.get("line"), int) and not isinstance(data.get("line"), bool) else None,
        )

    def __str__(self) -> str:
        return f"{self.where}: {self.message}" if self.path else self.message


@dataclass(frozen=True)
class Finding:
    """One thing a lint rule reports: a shape that is declared, but not solid."""

    rule: str
    message: str
    path: tuple[str, ...] = ()
    file: str | None = None
    line: int | None = None

    @property
    def where(self) -> str:
        """The command path the finding was found at, as it is typed."""
        return " ".join(self.path) or "(root)"

    @property
    def location(self) -> str | None:
        """``file:line`` of the finding, when that is known."""
        if self.file is None or self.line is None:
            return None
        return f"{self.file}:{self.line}"


@dataclass(frozen=True)
class LintAt:
    """Where a shape is being linted: its command path, the directory file names are relative to, and the
    parsed source of the function it belongs to."""

    path: tuple[str, ...] = ()
    base: Path | None = None
    source: Source | None = None

    def under(self, name: str) -> LintAt:
        """The place of a shape declared under this one."""
        return LintAt((*self.path, name), self.base)

    def in_function(self, source: Source | None) -> LintAt:
        """The same place, inside the function whose source is ``source``."""
        return replace(self, source=source)

    def arg_line(self, name: str) -> int | None:
        """The line the parameter ``name`` is declared on, or the line its function starts on."""
        if self.source is None:
            return None
        found = self.source.arg_line(name)
        return found if found is not None else self.source.line

    def finding(self, shape: Shape, rule: str, message: str, *, line: int | None = None) -> Finding:
        """One finding of ``shape`` at this place."""
        facts = shape.facts
        return Finding(rule, message, self.path, relative(facts.file, self.base) if facts is not None else None, line)
