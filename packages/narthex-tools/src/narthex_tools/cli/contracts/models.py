"""The records of the ``narthex`` tool: what the linter found, and what ``narthex new`` would write."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from narthex.core.problems import Finding


@dataclass
class Report:
    """What the linter found: the findings, and the commands and inputs it read."""

    app: str
    commands: int = 0
    params: int = 0
    findings: list[Finding] = field(default_factory=lambda: [])

    @property
    def ok(self) -> bool:
        """True when the linter found nothing."""
        return not self.findings


@dataclass(frozen=True)
class NewTool:
    """What ``narthex new`` would write: the command name, the import package, the project root and its files."""

    name: str
    package: str
    directory: str
    root: Path
    files: dict[str, str]

    @property
    def existing(self) -> list[str]:
        """The files that are already there, by their path relative to the root."""
        return [relative for relative in self.files if (self.root / relative).exists()]


@dataclass(frozen=True)
class NewCommand:
    """What ``narthex add`` would write: the path it was asked for, the module, and its text."""

    path: str
    function: str
    root: Path
    relative: Path
    text: str

    @property
    def exists(self) -> bool:
        """True when the file is already there."""
        return (self.root / self.relative).exists()
