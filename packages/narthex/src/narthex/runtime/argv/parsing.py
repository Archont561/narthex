"""Command-path resolution and the public parsing façade.

The walker decides which command a line names; argparse remains responsible for
the command's own inputs. The lower-level parser is separate so completion can
use it without importing the walker.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ...core.errors import UsageError
from ...core.reflect import near
from ..models import Parsed, Resolved
from .parser import Parser
from .parser import parse as _parse
from .parser import probe as _probe
from .selection import walk
from .tokens import HELP_FLAGS, is_option, unknown_option
from .vocabulary import END_OF_OPTIONS

if TYPE_CHECKING:
    from ...core.declarations.command import Command
    from ...core.tree import Node

__all__ = ["Parser", "parse", "probe", "resolve"]


def resolve(tree: Node, tokens: list[str]) -> Resolved:
    """Find the node ``tokens`` name. Raises ``UsageError`` for an unknown command or option.

    The walk takes command words and steps over the root flags, wherever they
    stand. The first option that is not a root flag ends it, and the command of
    the node it stopped at parses the rest, so ``myapp --json invoice list
    --state open`` is the same command line as ``myapp invoice list --state
    open --json``.

    ``help`` is true only when a help flag asked for the help; a group that
    names no command of its own is a different answer, and the engine asks
    about that itself.
    """
    walked = walk(tree, tokens)
    if walked.stuck is not None:
        # Help dominates everything the line got wrong (§11.2): a help flag before
        # ``--`` is a request, whether the walk found it or the word it could not
        # place came first. Without this, ``demo nonsense --help`` answers with the
        # mistake instead of the help that would have shown the answer.
        if _wants_help(tokens):
            return Resolved(walked.node, [], True)
        if is_option(walked.stuck):
            raise UsageError(unknown_option(walked.stuck))
        raise UsageError(_unknown_command(walked.node, walked.stuck))
    asked = walked.help or _wants_help(walked.tokens)
    return Resolved(walked.node, [] if asked else walked.tokens, asked)


def _unknown_command(node: Node, name: str) -> str:
    """What to say about a word that names no command: the node, the word, and what it nearly was.

    The suggestion is drawn from the words under the node, sub-apps included,
    so that ``sho`` reaches ``show`` whether it is a command or a group.
    """
    under = [*node.commands, *node.apps]
    close = near(name, under)
    hint = f"; did you mean {close!r}?" if close is not None else ""
    return f"unknown command {name!r} under {' '.join(node.path)}{hint}"


def _wants_help(tokens: list[str]) -> bool:
    for token in tokens:
        if token == END_OF_OPTIONS:
            return False
        if token in HELP_FLAGS:
            return True
    return False


def probe(command: Command, tokens: list[str]) -> tuple[dict[str, Any], list[str]]:
    """What argparse collects from ``tokens`` and what it leaves over: completion's question, not a command run.

    Nothing is converted and nothing is reported. A line the parser refuses raises
    ``UsageError``, which completion reads as "nothing here".
    """
    return _probe(command, tokens)


def parse(command: Command, tokens: list[str]) -> Parsed:
    """Parse ``tokens`` against ``command``. Raises ``UsageError`` (exit 2)."""
    return _parse(command, tokens)
