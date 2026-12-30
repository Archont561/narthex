"""Structural ports used by commands and providers.

These protocols deliberately use ``Any`` at the framework boundary. The
contracts layer must not import either the application runtime or the project
domain model; implementations satisfy these ports structurally.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from .records import NewCommand, NewTool, Report


class ToolchainPort(Protocol):
    """What commands ask of the application toolchain."""

    def load(self, target: str, *, path: Path) -> Any:
        """Load the application that ``target`` names from ``path``."""
        ...

    def document(self, target: str, *, path: Path, source: bool = False, strict: bool = False) -> dict[str, Any]:
        """Serialize an application, optionally retaining source and strict findings."""
        ...

    def check(self, target: str, *, path: Path) -> Report:
        """Return declaration, documentation, settings, and project-layout findings."""
        ...

    def target_diagnostics(self, target: str, *, path: Path) -> list[dict[str, str]]:
        """Describe the target, its settings model, and its optional configuration."""
        ...

    def paths(self, target: str, *, path: Path) -> list[str]:
        """Return every command path of the application as it is typed."""
        ...

    def ir(self, target: str, *, path: Path, strict: bool = False) -> str:
        """Return the application's serialized IR as indented JSON."""
        ...

    def manifest(self, target: str, *, path: Path, strict: bool = False) -> str:
        """Return the application's manifest in its stored representation."""
        ...

    def drift(self, target: str, *, path: Path) -> str | None:
        """Return a description of manifest drift, or ``None`` when there is none."""
        ...

    async def run(self, target: str, args: str | None, *, path: Path, host: Any, env: Mapping[str, str], cwd: Path) -> int:
        """Run one command line with the supplied host, environment, and directory."""
        ...

    def version(self) -> str:
        """Return the installed version of the framework or this tools package."""
        ...

    def data(self, target: str, *, path: Path) -> dict[str, Any]:
        """Return the document consumed by the IR commands."""
        ...

    def routes(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Return one record per command, including its flags and definition site."""
        ...

    def dependencies(self, target: str, *, path: Path) -> list[dict[str, Any]]:
        """Return the dependency graph of the application."""
        ...

    def reference(self, target: str, *, path: Path) -> str:
        """Render the Markdown command reference from the application IR."""
        ...

    def explain(self, target: str, *, path: Path, words: list[str]) -> dict[str, Any]:
        """Explain the command and converted values that a command line would use."""
        ...


class ScaffoldPort(Protocol):
    """The files of a new CLI tool and the command modules added to one."""

    def plan(self, name: str, *, directory: str | None = None, package: str | None = None, cwd: Path) -> NewTool:
        """Plan a new tool without writing any files."""
        ...

    def write(self, tool: NewTool) -> list[Path]:
        """Write missing or explicitly forced files and return the paths written."""
        ...

    def plan_command(self, path: str, *, root: Path, package: str) -> NewCommand:
        """Plan one command module below an existing project root."""
        ...

    def write_command(self, command: NewCommand) -> Path:
        """Write a planned command module and return its path."""
        ...


class ClientGeneratorPort(Protocol):
    """A pure client generator supplied by a provider."""

    @property
    def EMITTERS(self) -> Mapping[str, Any]:
        """The available output emitters, keyed by target language."""
        ...

    @property
    def FILENAMES(self) -> Mapping[str, str]:
        """The output filename for each target language."""
        ...

    def generate(self, document: dict[str, Any], target: str, *, defs: dict[str, Any] | None = None) -> Any:
        """Generate one typed client from a manifest document."""
        ...


class ProjectLoaderPort(Protocol):
    """Read static project metadata without exposing the domain model to commands."""

    def read_project(self, directory: Path) -> Any:
        """Read and validate the project metadata below ``directory``."""
        ...


class OpencliPort(Protocol):
    """The pure OpenCLI projection supplied by a provider."""

    def write(self, document: Mapping[str, Any]) -> str:
        """Serialize an OpenCLI document."""
        ...

    def document(self, ir: Mapping[str, Any], *, version: str) -> dict[str, Any]:
        """Project an IR mapping into an OpenCLI document."""
        ...


__all__ = ["ClientGeneratorPort", "OpencliPort", "ProjectLoaderPort", "ScaffoldPort", "ToolchainPort"]
