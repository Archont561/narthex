"""Shell completion: what the words typed so far can be completed to.

``<app> __complete <words...>`` prints a directive line, ``:file`` or
``:none``, and then one candidate per line as ``value<TAB>description``. The
words are everything after the command name, up to and including the one being
typed, which may be empty. The scripts in ``templates/`` beside this module
call it on TAB; ``ShellKind.script`` renders one of them, and
``readme`` the ``readme.md.j2`` that is written beside them.

The cursor comes from the core: ``narthex_native.cursor`` walks the words and
says what the last one is, and this module turns that into candidates. A command
or sub-app name, a flag, and the values of an input: its ``Enum`` or ``Literal``
choices, what ``Option(complete=...)`` offers, or file names when the input is a
path.
"""

from __future__ import annotations

import inspect
import json
from typing import TYPE_CHECKING, Any, cast

from ..core.reflect import hints_of, instance_of, is_context, is_path, is_plan
from ..core.vocabulary import GLOBAL_HELP
from ..runtime.context import Plan
from ..runtime.invocation import new_invocation
from ..runtime.models import Cursor, Options
from .kinds import ShellKind
from .models import FILE, NONE, Completion

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.declarations.command import Input
    from ..core.tree import Node
    from ..runtime.context import AppContext
    from ..runtime.ports import Host


def _root_flags() -> list[tuple[str, str]]:
    """Every root flag with its help text, as ``--help`` lists them."""
    flags: list[tuple[str, str]] = []
    for spellings, text in GLOBAL_HELP:
        flags.extend((spelling.split(" ", 1)[0], text) for spelling in spellings.split(", "))
    return flags


ROOT_FLAGS = _root_flags()


def readme(app: str, *, env: Mapping[str, str], home: Path, overrides: Sequence[Path] = ()) -> str:
    """The README of a directory of completion scripts: every file, and where its shell loads it from.

    It is the template ``shell/readme.md.j2`` with ``app`` and ``shells``:
    every shell with the name of its file and the place it loads it from.
    ``overrides`` are the directories an app declares with ``App(...,
    templates=...)``: a template of the same name in one of them is rendered
    instead.
    """
    from ..templating.environment import render

    shells = [{"name": kind.value, "filename": kind.filename(app), "target": str(kind.default_path(app, env=env, home=home))} for kind in ShellKind]
    return render("shell/readme.md.j2", overrides=overrides, app=app, shells=shells)


def _names(node: Node, prefix: str) -> list[tuple[str, str]]:
    """The commands and sub-apps under ``node`` that start with ``prefix``."""
    return [(name, child.summary) for name, child in (*node.commands.items(), *node.apps.items()) if name.startswith(prefix)]


def _flags(node: Node, prefix: str) -> list[tuple[str, str]]:
    """The flags of the node's command and the root flags that start with ``prefix``."""
    out: list[tuple[str, str]] = []
    if node.command is not None:
        for param in node.command.options:
            flag = param.flag
            if flag is None:
                continue
            negative = "--no-" + flag[2:]
            if flag.startswith(prefix):
                out.append((flag, param.help or ""))
            if param.negatable and negative.startswith(prefix):
                out.append((negative, param.help or ""))
    out.extend((flag, text) for flag, text in ROOT_FLAGS if flag.startswith(prefix))
    return out


def _offered(param: Input, prefix: str, *, context: Callable[[], AppContext[Any]]) -> list[tuple[str, str]]:
    """What ``Option(complete=...)`` offers for ``prefix``: values, or ``(value, description)`` pairs.

    The callable takes the prefix, and the context as well when one of its
    parameters is annotated with the context class, as a dependency's is. A
    failure offers nothing: a half-typed line is not the place for an error.
    """
    fn = param.complete
    if fn is None:
        return []
    try:
        parameters = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        parameters = []
    hints = hints_of(fn) or {}
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    typed = False
    ctx_value: AppContext[Any] | None = None
    for item in parameters:
        if is_context(hints.get(item.name)):
            ctx_value = context()
            value: Any = ctx_value
        elif is_plan(hints.get(item.name)):
            if ctx_value is None:
                ctx_value = context()
            value = Plan(ctx_value)
        elif not typed:
            value = prefix
            typed = True
        else:
            break  # what follows keeps its default
        if item.kind is inspect.Parameter.KEYWORD_ONLY:
            kwargs[item.name] = value
        else:
            args.append(value)
    try:
        offered = fn(*args, **kwargs)
        out: list[tuple[str, str]] = []
        for entry in cast("list[Any]", offered):
            if instance_of(entry, tuple) and len(cast("tuple[Any, ...]", entry)) == 2:
                value, description = cast("tuple[Any, Any]", entry)
                out.append((str(value), str(description)))
            else:
                out.append((str(entry), ""))
        return [pair for pair in out if pair[0].startswith(prefix)]
    except Exception:
        return []


def _clean(pairs: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """The pairs a shell can be given: one line per candidate, with its description on the same line.

    A value a shell cannot type as one word is dropped, a description keeps
    its line, so a tab or a newline in it becomes a space, and a value offered
    twice is offered once.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for value, description in pairs:
        if not value or value in seen or any(char in value for char in "\t\r\n"):
            continue
        seen.add(value)
        out.append((value, description.replace("\t", " ").replace("\r", " ").replace("\n", " ")))
    return out


def _values(param: Input, prefix: str, *, context: Callable[[], AppContext[Any]]) -> list[tuple[str, str]]:
    """The values of ``param`` that start with ``prefix``: what its ``complete`` offers, else its choices."""
    if param.complete is not None:
        return _offered(param, prefix, context=context)
    return [(str(choice), "") for choice in (param.choices or ()) if str(choice).startswith(prefix)]


def _node_at(root: Node, path: Sequence[str]) -> Node:
    """Resolve a native path back to the live command tree."""
    node = root
    for name in path[1:]:
        node = node.commands[name] if name in node.commands else node.apps[name]
    return node


def _native_cursor(root: App[Any], words: Sequence[str]) -> tuple[Cursor, Mapping[str, Any]]:
    """Read the native cursor and map its names to live declarations."""
    import narthex_native

    answer = json.loads(narthex_native.cursor(json.dumps(root.document(), ensure_ascii=False), list(words)))
    node = _node_at(root.tree(), answer["path"])
    input_name = answer.get("input")
    param = next((item for item in (node.command.inputs if node.command is not None else ()) if item.name == input_name), None)
    at = Cursor(
        kind=cast("Any", answer["kind"]),
        node=node,
        prefix=answer.get("prefix") or "",
        input=param,
        flag=answer.get("flag"),
    )
    return at, answer.get("options") or {}


def _context(
    root: App[Any],
    node: Node,
    words: Sequence[str],
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    options: Mapping[str, Any],
) -> AppContext[Any]:
    """The context a ``Option(complete=...)`` callable is given: the node's own, with the root flags of the line."""
    raw = dict(options)
    raw["overrides"] = dict(raw.get("overrides") or {})
    return new_invocation(root, node, options=Options(**raw), host=host, env=env, cwd=cwd, argv=words).ctx


def complete(root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> Completion:
    """What ``words`` complete to: the candidates, and the directive that tells the shell how to treat them.

    ``words`` are the tokens after the command name, ending with the one being
    typed, which may be empty. An unknown command or option yields nothing, so
    a half-typed line never prints an error.
    """
    try:
        root.tree()
    except Exception:
        # An app that cannot build has no live declarations to complete.
        return Completion([])
    # Do not turn a missing or broken native extension into an empty completion:
    # M-6 requires the extension, and hiding that installation error is a fallback.
    at, native_options = _native_cursor(root, words)
    out: list[tuple[str, str]] = []
    if at.kind == "value" and at.input is not None:
        param = at.input
        out = _values(param, at.prefix, context=lambda: _context(root, at.node, words, host=host, env=env, cwd=cwd, options=native_options))
        if at.flag is not None:
            out = [(f"{at.flag}={value}", description) for value, description in out]
        elif param.positional:
            # An app that is also a command offers both: what is under it, and what it takes itself.
            out = _names(at.node, at.prefix) + out
        out = _clean(out)
        # File names are for when the app offers nothing itself: a shell cannot show both at once.
        return Completion(out, FILE if not out and is_path(param.type) else NONE)
    match at.kind:
        case "flag":
            out = _flags(at.node, at.prefix)
        case "name":
            out = _names(at.node, at.prefix)
        case _:
            pass  # a word that completes nothing
    return Completion(_clean(out))
