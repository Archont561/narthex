"""The terminal: completion for bash, zsh, fish and PowerShell, and the interactive session."""

from .kinds import ShellKind
from .service import Shell, get_shell

__all__ = ["Shell", "ShellKind", "get_shell"]
