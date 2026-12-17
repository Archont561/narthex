"""The protocol of the shell service: what the engine and the built-in commands ask of it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, TextIO

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.declarations.group import CommandGroup
    from ..runtime.ports import Host
    from .kinds import ShellKind
    from .models import Completion


class ShellPort(Protocol):
    """What an app's shell service answers: the completions, the scripts that install them, the session."""

    def complete(self, root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> Completion:
        """The completions for ``words``: the tokens after the command name, ending with the one being typed."""
        ...

    def complete_line(self, root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> int:
        """Write the directive and the completions for ``words`` to the host's stdout. It always succeeds."""
        ...

    def script(self, kind: ShellKind, app: str, *, overrides: Sequence[Path] = ()) -> str:
        """The completion script of ``kind`` for ``app``."""
        ...

    def default_path(self, kind: ShellKind, app: str, *, env: Mapping[str, str], home: Path) -> Path:
        """Where ``kind`` loads the completion script of ``app`` from."""
        ...

    def target(self, kind: ShellKind, app: str, path: str | None = None, *, cwd: Path, env: Mapping[str, str]) -> Path:
        """Where to write the completion script of ``app``: ``path`` under ``cwd``, or where ``kind`` loads it from."""
        ...

    async def session(
        self,
        root: App[Any],
        *,
        stdin: TextIO,
        stdout: TextIO,
        stderr: TextIO,
        interactive: bool,
        env: Mapping[str, str],
        cwd: Path,
    ) -> None:
        """Read command lines and run them until ``exit``, ``quit`` or the end of input."""
        ...

    def group(self) -> CommandGroup[Any]:
        """The built-in ``<app> shell`` commands: the service's own command group."""
        ...
