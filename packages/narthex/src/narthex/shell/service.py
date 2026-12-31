"""The shell service: completion, the scripts that install it, and the interactive session.

Every app has one, ``app.shell``. The built-in ``<app> shell`` commands take it
as ``Depends(get_shell)``, and ``<app> __complete`` asks it for candidates. What
each shell needs is a method of ``ShellKind``.
Replace the service, on the app (``App(..., shell=MyShell())``) or for one test
with ``app.dependency_overrides[get_shell]``, to change how an app completes or
how its session behaves.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from ..runtime.context import AppContext  # noqa: TC001  # get_shell is a reflected dependency
from .complete import complete
from .ports import ShellPort  # noqa: TC001  # get_shell is a reflected dependency
from .session import session

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ..app import App
    from ..core.declarations.group import CommandGroup
    from ..runtime.ports import Host
    from .kinds import ShellKind
    from .models import Completion


class Shell:
    """The terminal side of an app: what it completes, the scripts that install it, and its session."""

    def complete(self, root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> Completion:
        """The completions for ``words``: the tokens after the command name, ending with the one being typed."""
        return complete(root, words, host=host, env=env, cwd=cwd)

    def complete_line(self, root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> int:
        """Write the directive and the completions for ``words`` to the host's stdout. It always succeeds."""
        out = host.stdout
        if out is not None:
            found = self.complete(root, words, host=host, env=env, cwd=cwd)
            out.write(found.directive + "\n")
            for value, description in found.candidates:
                out.write(f"{value}\t{description}\n" if description else f"{value}\n")
        return 0

    def script(self, kind: ShellKind, app: str, *, overrides: Sequence[Path] = ()) -> str:
        """The completion script of the app named ``app`` for one shell, from the templates of ``overrides`` first."""
        return kind.script(app, overrides=overrides)

    def default_path(self, kind: ShellKind, app: str, *, env: Mapping[str, str], home: Path) -> Path:
        """Where ``kind`` loads the completion script of ``app`` from."""
        return kind.default_path(app, env=env, home=home)

    def target(self, kind: ShellKind, app: str, path: str | None = None, *, cwd: Path, env: Mapping[str, str]) -> Path:
        """Where to write the completion script of ``app``: ``path`` under ``cwd``, or where ``kind`` loads it from."""
        if path is not None:
            return cwd / path
        home = Path(env["HOME"]) if env.get("HOME") else Path.home()
        return self.default_path(kind, app, env=env, home=home)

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
        await session(root, stdin=stdin, stdout=stdout, stderr=stderr, interactive=interactive, env=env, cwd=cwd)

    def group(self) -> CommandGroup[Any]:
        """The built-in ``<app> shell`` commands: the service's own command group."""
        # Registered by the app composition root.

        return command_group()


def get_shell(ctx: AppContext[Any]) -> ShellPort:
    """The shell service of the running app: what ``Depends(get_shell)`` provides."""
    return ctx.app.shell


def _missing_group() -> CommandGroup[Any]:
    raise RuntimeError("the built-in command group is not registered")


_group_factory = _missing_group


def register_group(factory: Callable[[], CommandGroup[Any]]) -> None:
    """Register the built-in command group with the composition root."""
    global _group_factory
    _group_factory = factory


def command_group() -> CommandGroup[Any]:
    """Return the registered built-in command group."""
    return _group_factory()
