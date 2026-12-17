"""Where a command line points: the walk over the words, and the root flags it steps over.

The walk takes command words and steps over the root flags, wherever they stand, so
``myapp --json invoice list --state open`` is the same command line as
``myapp invoice list --state open --json``. An option that is neither a root flag nor
one the command under the node declares ends it, and ``resolve``
refuses it by name.

``cursor`` is the same walk for a line that is still being typed: it says what the
last word is — a name, a flag, the value of an input, or nothing — and never raises.
Completion is then the parser's answer, not a second parser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from ...core.errors import UsageError
from ...core.reflect import instance_of
from ...core.vocabulary import GLOBAL_ALIASES, GLOBAL_SWITCHES, GLOBAL_VALUE_FLAGS, VERSION_FLAG
from ..models import Cursor, Options
from .vocabulary import END_OF_OPTIONS, SENTINEL, SETS

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from ...core.declarations.command import Command, Input
    from ...core.tree import Node

#: The flags that ask for the help of the node they stand under, wherever on the line they stand.
HELP_FLAGS = ("--help", "-h")
_NEGATIVE = re.compile(r"-\.?\d")


def is_option(token: str) -> bool:
    """True for a token that is an option word: it starts with a dash and is not a negative number."""
    return token.startswith("-") and _NEGATIVE.match(token) is None


@dataclass(frozen=True)
class Walk:
    """Where the tokens lead: the node they name, and the tokens its own command parses.

    ``stuck`` is what the walk could not take: a word that names nothing under
    a group, or the option that stood before it. ``resolve`` makes that a
    usage error, and words it against ``node`` -- the group the walk reached,
    which is where a suggestion is drawn from. ``open`` is true when the tokens end with a
    root flag that still needs its value, so that the next word is that value.
    """

    node: Node
    tokens: list[str]
    help: bool
    stuck: str | None
    open: bool = False


def walk(tree: Node, tokens: Sequence[str], *, stop_at_help: bool = True, last: bool = False) -> Walk:
    """Find the node ``tokens`` name, without raising for a line that names nothing.

    An option that is not a root flag and not one the command under ``node``
    declares ends the walk: it is a word that names nothing, as an unknown
    command is. With ``stop_at_help`` a help flag ends it too; completion walks
    past one. With ``last`` the walk is for the word still being typed, so it
    keeps going past an option it cannot place yet — that option may belong to
    a command the rest of the line names — and reports it as ``stuck`` all the
    same.
    """
    node, ahead = tree, tree  # ahead: how far the words got when the walk came upon an option it could not place
    index = 0
    flags: list[str] = []
    open_value = False
    while index < len(tokens):
        token = tokens[index]
        if token == END_OF_OPTIONS:
            break
        if stop_at_help and token in (*HELP_FLAGS, VERSION_FLAG):
            return Walk(node, [], True, None)
        if is_option(token):
            name, sep, _ = token.partition("=")
            if name in GLOBAL_SWITCHES or name in GLOBAL_ALIASES:
                flags.append(token)
                index += 1
                continue
            if name in GLOBAL_VALUE_FLAGS:
                flags.append(token)
                if not sep and index + 1 < len(tokens):
                    flags.append(tokens[index + 1])
                    index += 2
                else:
                    index += 1
                    open_value = not sep
                continue
            if node.command is not None:
                break  # what follows is the command's input, and the command's own inputs are for argparse to judge
            if last:
                ahead, ahead_tokens = _ahead(tree, tokens, index, flags)
                return Walk(ahead, ahead_tokens, False, name, open_value)
            return Walk(node, [], False, name)  # likewise, the node under which the option stood
        child = node.apps.get(token) or node.commands.get(token)
        if child is not None:
            node = ahead = child
            index += 1
            continue
        if node.command is None:
            if last:
                return Walk(node, [*flags, *tokens[index:]], False, token, open_value)
            return Walk(node, [], False, token)  # the node the walk reached: what a suggestion is drawn from
        break
    if last:
        return Walk(node, [*flags, *tokens[index:]], False, None, open_value)
    return Walk(ahead, [*flags, *tokens[index:]], False, None, open_value)


def _ahead(tree: Node, tokens: Sequence[str], start: int, flags: list[str]) -> tuple[Node, list[str]]:
    """Where a line still being typed goes after an option that is not the root's.

    The option belongs to whichever command the rest of the line reaches — an option
    written before the word that names its own command may well be that command's — so
    the walk steps over the word that names the node and hands the command what it
    parses: the option, cut from the rest at the place it was written. A word that names
    nothing under the root ends the search, and the line ends with the root.
    """
    rest = tokens[start + 1 :]
    node: Node = tree
    named: list[int] = []  # the words that named the node, which are not the command's to parse
    for index, token in enumerate(rest):
        if token == END_OF_OPTIONS:
            break
        if is_option(token):
            continue
        child = node.apps.get(token) or node.commands.get(token)
        if child is None:
            break
        node = child
        named.append(index)
    if not named:
        return tree, [*flags, *tokens[start:]]
    return node, [*flags, tokens[start], *(t for i, t in enumerate(rest) if i not in named)]


def cursor(tree: Node, words: Sequence[str]) -> Cursor:
    """What the last of ``words`` is on the line they spell: the word being typed, and how much of it is typed.

    ``words`` are the tokens after the command name, ending with the one being
    typed, which may be empty. Nothing raises: a line the parser refuses
    completes nothing.
    """
    from .parsing import probe  # deferred: parsing walks through this module, so the package would not import otherwise

    current = words[-1] if words else ""
    walked = walk(tree, list(words[:-1]), stop_at_help=False, last=True)
    node = walked.node
    if walked.stuck is not None and not is_option(walked.stuck):
        return Cursor("none", node, current)  # the line already names nothing: nothing to complete it to
    if walked.open:
        return Cursor("none", node, current)  # the value of --set, which is KEY=VALUE
    if is_option(current) and END_OF_OPTIONS not in walked.tokens:
        name, sep, value = current.partition("=")
        if not sep:
            return Cursor("flag", node, current)
        param = option_of(node.command, name) if node.command is not None else None
        if param is None or param.negatable:
            return Cursor("none", node, value, None, name)
        return Cursor("value", node, value, param, name)
    command = node.command
    if command is None:
        return Cursor("name", node, current)
    try:
        got, extras = probe(command, [*walked.tokens, SENTINEL])
    except UsageError:
        return Cursor("none", node, current)
    if any(is_option(token) for token in extras):
        return Cursor("none", node, current)  # an option the command does not have
    if instance_of(got.get(SETS), list) and SENTINEL in got[SETS]:
        return Cursor("none", node, current)
    param = holding(command, got, SENTINEL)
    if param is None:
        return Cursor("name", node, current)
    return Cursor("value", node, current, param)


def options_in(tokens: list[str]) -> Options:
    """The root flags among ``tokens``, without parsing: what the error report needs when parsing failed."""
    switches: set[str] = set()
    overrides: dict[str, str] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == END_OF_OPTIONS:
            break
        name, sep, value = token.partition("=")
        flag = GLOBAL_ALIASES.get(name, name)
        if flag in GLOBAL_SWITCHES:
            switches.add(flag)
        elif flag in GLOBAL_VALUE_FLAGS:
            if not sep and index + 1 < len(tokens):
                index += 1
                value = tokens[index]
            key, has_value, text = value.partition("=")
            if has_value and key:
                overrides[key] = text
        index += 1
    return Options(
        json="--json" in switches,
        table="--table" in switches,
        dry_run="--dry-run" in switches,
        no_input="--no-input" in switches,
        yes=("--yes" in switches) or ("-y" in switches),
        debug="--debug" in switches,
        no_color="--no-color" in switches,
        overrides=overrides,
    )


def option_of(command: Command | None, name: str) -> Input | None:
    """The option ``name`` belongs to: its flag, or the negative spelling of a switch."""
    for param in command.options if command is not None else ():
        if param.flag == name:
            return param
        if param.negatable and param.flag is not None and name == "--no-" + param.flag[2:]:
            return param
    return None


def holding(command: Command, got: Mapping[str, Any], token: str) -> Input | None:
    """The input whose value ``token`` stands as: the one word that is not its flag, or the tail of ``--set``."""
    for param in command.inputs:
        value = got.get(param.name)
        if value == token:
            return param
        if instance_of(value, list) and token in cast("list[Any]", value):
            return param
    return None
