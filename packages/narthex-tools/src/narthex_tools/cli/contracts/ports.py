"""The protocols of the ``narthex`` tool: what its commands ask of the toolchain and of the scaffold."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from narthex.app import App
    from narthex.runtime.ports import Host
    from narthex_tools.cli.contracts.models import NewCommand, NewTool, Report


class ToolchainPort(Protocol):
    """What ``narthex`` works on: the app a target names, loaded, described, checked and run."""

    def load(self, target: str, *, path: Path) -> App[Any]:
        """The app ``target`` names, imported from the project under ``path``."""
        ...

    def document(self, target: str, *, path: Path, source: bool = False, strict: bool = False) -> dict[str, Any]:
        """What the serializer writes for the app; one that does not build is a startup failure here."""
        ...

    def check(self, target: str, *, path: Path) -> Report:
        """Every problem the linter finds in the app: its declarations, its documentation, the source of its commands."""
        ...

    def target_diagnostics(self, target: str, *, path: Path) -> list[dict[str, str]]:
        """The target, settings model, and local config file of an app."""
        ...

    def paths(self, target: str, *, path: Path) -> list[str]:
        """Every command path of the app, as it is typed."""
        ...

    def ir(self, target: str, *, path: Path, strict: bool = False) -> str:
        """What the serializer writes for the app, as indented JSON."""
        ...

    def manifest(self, target: str, *, path: Path, strict: bool = False) -> str:
        """The manifest text of the app: its IR, as the file holds it."""
        ...

    def drift(self, target: str, *, path: Path) -> str | None:
        """What is stale between the manifest file and the code; ``None`` when nothing is."""
        ...

    async def run(self, target: str, args: str | None, *, path: Path, host: Host, env: Mapping[str, str], cwd: Path) -> int:
        """Run the app with ``args`` and return the exit code of the command."""
        ...

    def version(self) -> str:
        """The installed version of narthex, or the version of the package it is imported from."""
        ...

    def data(self, target: str, *, path: Path) -> dict[str, Any]:
        """The document the IR commands read: everything ``ir`` writes, parsed once."""
        ...

    def routes(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Every command as a record: its path, the flags it takes, and where it is defined.

        The CLI half of ``narthex routes``. What a route means over HTTP is doc-14's
        business and is not answered here.
        """
        ...

    def dependencies(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Every dependency a command asks for, by the name it is provided under and who asks for it."""
        ...

    def reference(self, target: str, *, path: Path) -> str:
        """The Markdown reference of the app, rendered from its IR: one section per command."""
        ...

    def explain(self, target: str, *, path: Path, words: list[str]) -> dict[str, Any]:
        """What a run of ``words`` would do: the command it would reach and the values it would resolve."""
        ...


class ScaffoldPort(Protocol):
    """The files of a new CLI tool: what ``narthex new`` would write, and writing it."""

    def plan(self, name: str, *, directory: str | None = None, package: str | None = None, cwd: Path) -> NewTool:
        """What a new tool called ``name`` would be: its package, its root under ``cwd``, and its files."""
        ...

    def write(self, tool: NewTool) -> list[Path]:
        """Write missing files, or differing files when ``tool.force`` is true; skip identical files."""
        ...

    def plan_command(self, path: str, *, root: Path, package: str) -> NewCommand:
        """What ``narthex add`` would write for the command ``path`` in the project rooted at ``root``."""
        ...

    def write_command(self, command: NewCommand) -> Path:
        """Write the module of ``command``; returns the path written."""
        ...
