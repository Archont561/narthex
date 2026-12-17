"""The shells completion is written for: what each one is called, and where it loads its script from.

Everything that differs between bash, zsh, fish and PowerShell is a method of
``ShellKind``, so a command only has to name a shell. The completion engine that
uses it is ``narthex.shell.complete``.
"""

from __future__ import annotations

import os
import re
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..core.errors import NarthexError, UsageError
from ..core.vocabulary import valid_name

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ..runtime.context import AppContext


class ShellKind(StrEnum):
    """The shells narthex writes completion scripts for, and what each one needs.

    Everything that differs between the shells is a method here, so a command
    only has to name a shell: ``detect`` finds the one the invocation runs
    under, ``convert`` turns a token into one, ``script`` and ``default_path``
    are its completion script and the place it loads it from, ``filename`` is
    what the script is called in a directory of scripts, and ``next_steps`` is
    what to tell the user once the script is written.
    """

    bash = "bash"
    zsh = "zsh"
    fish = "fish"
    powershell = "powershell"

    @classmethod
    def names(cls) -> str:
        """Every shell, as it is typed: ``bash, zsh, fish, powershell``."""
        return ", ".join(member.value for member in cls)

    @classmethod
    def convert(cls, raw: str) -> ShellKind:
        """The shell a token names: what ``Option(convert=...)`` uses.

        ``cmd`` and ``sh`` are refused with the reason: they have no
        programmable completion, so there is no script to write for them.
        """
        try:
            return cls(raw)
        except ValueError:
            if raw in ("cmd", "cmd.exe"):
                raise ValueError("cmd.exe has no programmable completion, so there is no script to write for it") from None
            if raw in ("sh", "dash", "ash"):
                raise ValueError(f"{raw} has no programmable completion, so there is no script to write for it") from None
            raise ValueError(f"{raw!r} is not one of {cls.names()}") from None

    @classmethod
    def detect(cls, ctx: AppContext[Any]) -> ShellKind:
        """The shell this invocation runs under: the one ``$SHELL`` names. What ``Option(default_factory=...)`` uses.

        Without ``$SHELL``, a ``PSModulePath`` in the environment means
        PowerShell. Otherwise a usage error: which script to write cannot be
        guessed.
        """
        variable = ctx.env.get("SHELL")
        if not variable and ctx.env.get("PSModulePath"):
            return ShellKind.powershell
        try:
            return cls(Path(variable or "").name)
        except ValueError:
            raise UsageError(
                f"cannot tell which shell to use from SHELL={variable or '(unset)'}",
                hint=f"pass --shell {cls.names()}",
            ) from None

    def script(self, app: str, *, overrides: Sequence[Path] = ()) -> str:
        """The completion script of this shell for the command ``app``.

        It is the template ``shell/<shell>.j2`` with ``app``, the command as it
        is typed, and ``fn``, its name as a function name, which a dash or a
        dot cannot be part of. ``overrides`` are the directories an app
        declares with ``App(..., templates=...)``: a template of the same name
        in one of them is rendered instead.
        """
        if not valid_name(app):
            raise NarthexError(f"cannot write a completion script for the name {app!r}")
        from ..templating.environment import render

        return render(f"shell/{self.value}.j2", overrides=overrides, app=app, fn=re.sub(r"[^A-Za-z0-9_]", "_", app))

    def filename(self, app: str) -> str:
        """What this shell's script is called in a directory of scripts: ``myapp.bash``, ``_myapp``, ``myapp.fish``, ``myapp.ps1``."""
        match self:
            case ShellKind.zsh:
                return f"_{app}"
            case ShellKind.bash:
                return f"{app}.bash"
            case ShellKind.fish:
                return f"{app}.fish"
            case _:
                return f"{app}.ps1"

    def default_path(self, app: str, *, env: Mapping[str, str], home: Path) -> Path:
        """Where this shell loads the completion script of ``app`` from."""
        match self:
            case ShellKind.bash:
                data = env.get("XDG_DATA_HOME") or str(home / ".local" / "share")
                return Path(data) / "bash-completion" / "completions" / app
            case ShellKind.zsh:
                return home / ".zfunc" / f"_{app}"
            case ShellKind.fish:
                config = env.get("XDG_CONFIG_HOME") or str(home / ".config")
                return Path(config) / "fish" / "completions" / f"{app}.fish"
            case _:
                for entry in env.get("PSModulePath", "").split(os.pathsep):
                    if entry:
                        return Path(entry) / app / f"{app}.psm1"
                modules = home / "Documents" / "PowerShell" / "Modules" if os.name == "nt" else home / ".local" / "share" / "powershell" / "Modules"
                return modules / app / f"{app}.psm1"

    def next_steps(self, target: Path) -> list[str]:
        """What to tell the user once this shell's script is in ``target``."""
        match self:
            case ShellKind.bash:
                return [
                    f"bash-completion loads {target} by itself; start a new shell.",
                    f"Without that package, add this to ~/.bashrc: source {target}",
                ]
            case ShellKind.zsh:
                return [
                    "Add these lines to ~/.zshrc, then start a new shell:",
                    f"fpath=({target.parent} $fpath)",
                    "autoload -Uz compinit && compinit",
                ]
            case ShellKind.fish:
                return [f"fish loads {target} by itself; start a new shell."]
            case _:
                return [
                    "Add this line to your $PROFILE, then start a new shell:",
                    f"Import-Module {target.stem}",
                ]
