"""Lint rules: what one rule declares, and the set a linter applies to a shape.

A rule says which shapes it has something to say about and what it finds in one. The
declarations it reads are ``narthex.core.declarations.base``; what it reports is
``narthex.core.problems``. A rule lives with the linter that uses it
(``narthex_tools.cli.services.linter``); this is only what one has to be.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from .source import Source

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from .declarations.base import Shape
    from .problems import Finding, LintAt


class Rule(Protocol):
    """One lint rule: what it applies to, and what it finds."""

    name: str

    def applies(self, shape: Shape) -> bool:
        """True when this rule has something to say about ``shape``."""
        ...

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """The findings of this rule for ``shape``, located at ``at``."""
        ...


class RuleSet:
    """The rules a linter applies. It parses the source of each function declaration before the rules see it."""

    def __init__(self, rules: Iterable[Rule]) -> None:
        self.rules = tuple(rules)

    def source_of(self, shape: Shape) -> Source | None:
        """The parsed source of a function declaration."""
        facts = shape.facts
        return Source.of(facts) if facts is not None else None

    def check(self, shape: Shape, at: LintAt) -> list[Finding]:
        """Every finding the rules that apply to ``shape`` have."""
        place = at.in_function(self.source_of(shape))
        return [finding for rule in self.rules if rule.applies(shape) for finding in rule.check(shape, place)]
