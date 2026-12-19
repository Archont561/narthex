"""The ports the automation commands take: what they need from outside, as protocols.

A port names the capability, never the process behind it; `providers` wires an
implementation and `adapters` holds one. A test replaces the provider with a
fake through `run(..., replace=...)`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProjectDocs:
    """What ``crossgrain project docs --dry-run`` said: its combined output and exit status."""

    output: str
    returncode: int


class CrossgrainPort(Protocol):
    """Crossgrain's CLI, as a command sees it."""

    def project_docs(self, project: str) -> ProjectDocs:
        """The dry-run of one project's generated documentation."""
        ...
