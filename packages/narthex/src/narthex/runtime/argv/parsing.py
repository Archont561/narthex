"""What the command under the line gets: its own inputs, and the root flags taken off the line.

The line reaches this half already walked: ``resolve`` names the command and hands
over the tokens that command parses. Those tokens are rewritten and given to argparse,
which is the only judge of what the command accepts — so an option the command does not
declare is reported by name here, not by the walk.
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NoReturn, cast

from ...core.conversion import convert
from ...core.errors import UsageError
from ...core.reflect import instance_of, item_type, near
from ...core.vocabulary import GLOBAL_ALIASES, GLOBAL_SWITCHES, GLOBAL_VALUE_FLAGS, VERSION_FLAG
from ..models import Options, Parsed, Resolved
from .selection import HELP_FLAGS, is_option, walk
from .vocabulary import END_OF_OPTIONS, GLOBALS, SETS, SUPPRESS, argparse_word

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ...core.declarations.command import Command, Input
    from ...core.tree import Node

#: The switches an option written before the command word is most often a misspelling of.
_NEAR = (*GLOBAL_SWITCHES, VERSION_FLAG, *GLOBAL_ALIASES, *GLOBAL_VALUE_FLAGS)

#: argparse's consumable negative-number rule, pinned across CPython versions.
_ARGPARSE_NEGATIVE_NUMBER = re.compile(r"^-\d+$|^-\d*\.\d+$")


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
            raise UsageError(_unknown_option(walked.stuck))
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


def _unknown_option(name: str) -> str:
    """What to say about an option the run does not have: the root flag it nearly is, or where root flags stand."""
    close = near(name, _NEAR)
    if close:
        return f"unknown option {name}; did you mean {close}?"
    return f"unknown option {name}; the root flags are listed in --help, and a command's own options go after its name"


def _wants_help(tokens: list[str]) -> bool:
    for token in tokens:
        if token == END_OF_OPTIONS:
            return False
        if token in HELP_FLAGS:
            return True
    return False


def _options(switches: set[str], overrides: dict[str, str]) -> Options:
    return Options(
        json="--json" in switches,
        table="--table" in switches,
        dry_run="--dry-run" in switches,
        no_input="--no-input" in switches,
        yes="--yes" in switches,
        debug="--debug" in switches,
        no_color="--no-color" in switches,
        overrides=overrides,
    )


class Parser(argparse.ArgumentParser):
    """``argparse.ArgumentParser`` with the framework's failures: a ``UsageError``, nothing printed."""

    def __init__(self) -> None:
        super().__init__(prog="narthex", add_help=False, allow_abbrev=False, exit_on_error=False)
        # CPython 3.14 broadened argparse's private matcher. The grammar pins
        # the older strict rule for values and positional filling on every version.
        self._negative_number_matcher = _ARGPARSE_NEGATIVE_NUMBER

    def error(self, message: str) -> NoReturn:
        """Fail the parse with a usage error; argparse prints nothing."""
        raise UsageError(message)

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        """Fail the parse with a usage error, whatever status argparse asked for."""
        raise UsageError(message.strip() if message else "the parser stopped")


class _Switch(argparse.Action):
    """A root switch: remembered in a set, never a value."""

    def __init__(self, option_strings: list[str], dest: str, **kwargs: Any) -> None:
        super().__init__(option_strings, dest, nargs=0, default=SUPPRESS, **kwargs)

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        seen: set[str] | None = getattr(namespace, self.dest, None)
        if seen is None:
            seen = set()
            setattr(namespace, self.dest, seen)
        name = option_string or self.option_strings[0]
        seen.add(GLOBAL_ALIASES.get(name, name))


def _declare(parser: Parser, command: Command) -> None:
    """Add the command's inputs and the root flags. Nothing is required or converted here: see ``parse``."""
    for p in command.positionals:
        # ``nargs="*"`` is "every word left": what a command that wraps another
        # tool is made of. The rest take one word each.
        parser.add_argument(p.name, nargs="*" if p.variadic else "?", default=SUPPRESS)
    for p in command.options:
        if p.flag is None:
            raise RuntimeError(f"option {p.name!r} has no flag")
        if p.negatable:
            parser.add_argument(p.flag, dest=p.name, action="store_const", const=True, default=SUPPRESS)
            parser.add_argument("--no-" + p.flag[2:], dest=p.name, action="store_const", const=False, default=SUPPRESS)
        elif p.repeatable:
            parser.add_argument(p.flag, dest=p.name, action="append", default=SUPPRESS)
        else:
            parser.add_argument(p.flag, dest=p.name, default=SUPPRESS)
    for flag in (*GLOBAL_SWITCHES, *GLOBAL_ALIASES):
        parser.add_argument(flag, dest=GLOBALS, action=_Switch)
    for flag in GLOBAL_VALUE_FLAGS:
        parser.add_argument(flag, dest=SETS, action="append", default=SUPPRESS)


@dataclass(frozen=True)
class _Prepared:
    """What argparse is given: the tokens, and what the framework must still say about them."""

    argv: list[str]
    end: int | None
    invalid: dict[str, str]
    off: tuple[int, Input] | None
    #: Where each word of the variadic stands in ``argv``, in order. argparse is given
    #: the words a variadic collected *and* refuses to treat a later ``-x`` as one, so
    #: a prepared line says here which leftovers are the rest of the line, not errors.
    variadic: tuple[int, ...] = ()
    #: The same words, as ``(in argv, in the line)``. The two differ as soon as the
    #: rewrite drops or moves a token -- ``--force=false`` becomes one token, a switch
    #: of a command's own is left for the command -- and a word found in ``argv`` must
    #: be matched back to the word the line spelled.
    places: tuple[tuple[int, int], ...] = ()


def _option_flag(param: Input) -> str:
    """The flag of an input in the options list, or an internal invariant error."""
    if param.flag is None:
        raise RuntimeError(f"option {param.name!r} has no flag")
    return param.flag


def _rewrite(command: Command, tokens: list[str]) -> _Prepared:
    """Spell the framework's switch syntax the way argparse takes it.

    ``--force=false`` becomes ``--no-force`` and ``--force=true`` becomes
    ``--force``, since argparse's ``store_const`` takes no value. A value that is
    not a boolean is kept in ``invalid`` and reported when the flag is converted,
    so that it does not jump the queue of the other usage errors.
    """
    switches: dict[str, Input] = {}
    for p in command.options:
        flag = _option_flag(p)
        if p.negatable:
            switches[flag] = p
            switches["--no-" + flag[2:]] = p

    variadic = next((p.name for p in command.inputs if p.variadic), None)
    #: The options whose value is the *next* token, and so is not a word of the
    #: variadic even though it does not look like a flag. Without this
    #: ``explain --target demo check`` reads ``demo`` as the first word.
    valued = {p.flag for p in command.options if p.flag is not None and not p.negatable and not p.repeatable}
    expect: str | None = None
    words: list[tuple[int, int]] = []
    started = False
    argv: list[str] = []
    invalid: dict[str, str] = {}
    end: int | None = None
    off: tuple[int, Input] | None = None
    for i, token in enumerate(tokens):
        if expect is not None:
            # The previous token named an option of this command; this one is its
            # value, and a value is never a word of "the rest of the line".
            argv.append(token)
            expect = None
            continue
        if token == END_OF_OPTIONS and end is None:
            end = i
        elif end is None and variadic is not None and started:
            # Once "the rest of the line" has a word, every word after it is one of
            # them: a wrapper's tool has flags of its own and the wrapper does not
            # know them. The exception is a flag of the framework itself, which can
            # neither be a word of the tool's (``run ps --json`` would silently stop
            # being JSON) nor be told apart from one -- and which a variadic can
            # never make "closed", because no word can follow it.
            if not _is_global(token) and not _is_own(token, switches, valued):
                words.append((len(argv), i))
                argv.append(token)
                continue
            if token in valued:
                # An option of this command is still an option after the words
                # have begun: the wrapper does not know its tool's flags, but it
                # knows its own, and its value is the next token.
                expect = token
        elif end is None:
            name, sep, value = token.partition("=")
            if end is None and not sep and name in valued and not _is_global(token):
                expect = name
            param = switches.get(name)
            if param is not None:
                flag = _option_flag(param)
                invalid.pop(param.name, None)
                if sep:
                    try:
                        truth = convert(param.type, value, what=flag)
                    except UsageError:
                        invalid[param.name] = value
                        argv.append(flag)
                    else:
                        argv.append(flag if truth else "--no-" + flag[2:])
                        if param.required and not truth and off is None:
                            off = (i, param)
                    continue
                if param.required and name != flag and off is None:
                    off = (i, param)
        if variadic is not None and _is_a_word(token, i, end) and (not is_option(token) or (end is not None and end < i)):
            # Under ``--`` every word is a value, so the rest of the line goes on
            # past it; and once it has begun, an option is a value too.
            started = True
            words.append((len(argv), i))
        argv.append(argparse_word(token, i, end, has_variadic=variadic is not None))
    return _Prepared(argv, end, invalid, off, tuple(at for at, _ in words), tuple(words))


def _is_own(token: str, switches: dict[str, Input], valued: set[str]) -> bool:
    """True for a flag of the command being parsed, with or without ``=value``.

    A wrapper does not know its tool's flags, but it knows its own: once the rest
    of the line has begun, an option of the command is still the command's, and
    this is what tells the two apart.
    """
    name, sep, _ = token.partition("=")
    del sep  # ``--opt=value`` names the same option as ``--opt value``
    return name in switches or name in valued


def _is_a_word(token: str, index: int, end: int | None) -> bool:
    """True for a token of the line that can be a word of the variadic: the first ``--`` is the split, and is not one.

    A *second* ``--`` is a word like any other -- only the first one splits (§11.3) --
    and so is a ``--`` that stands after the first, which is what ``rest a -- --`` is.
    """
    return token != END_OF_OPTIONS or (end is not None and end < index)


def _is_global(token: str) -> bool:
    """True for a flag of the framework itself: kept out of the variadic, so ``run ps --json`` is still JSON."""
    name = token.partition("=")[0]
    if name == VERSION_FLAG or name in HELP_FLAGS or name in GLOBAL_SWITCHES or name in GLOBAL_ALIASES:
        return True
    return any(name == flag or name.startswith(flag + "=") for flag in GLOBAL_VALUE_FLAGS)


def _unexpected(command: Command, word: str) -> str:
    """What to say about a word that is no input of the command: its text, unless the command has a secret input.

    When every input the word could have been meant for is a secret, the word is
    not echoed — an argument given in the wrong place is still the secret's
    value — and the refusal names the flags that take values instead.
    """
    secret = [param for param in command.inputs if param.secret and param.flag is not None]
    if not secret or not word:
        return f"unexpected argument {word!r}"
    flags = ", ".join(param.flag or "" for param in secret)
    return f"unexpected argument; a value given on its own belongs after the flag that takes it ({flags})"


def _unknown_option_here(command: Command, name: str) -> str:
    """What to say about an option this command does not have: the one it nearly is, or where root flags stand.

    The same rule the walk uses for a root flag, applied to the command's own:
    ``--time`` for ``--times`` is the mistake this exists for, and a refusal that
    does not name the fix leaves the reader to diff two words by eye.
    """
    flags = [param.flag for param in command.options if param.flag is not None]
    close = near(name, flags)
    if close:
        return f"unknown option {name}; did you mean {close}?"
    if name.startswith("--") and near(name, _NEAR):
        return _unknown_option(name)
    listing = f"; this command's options are {', '.join(flags)}" if flags else ""
    return f"unknown option {name}{listing}; the root flags are listed in --help, and a command's own options go after its name"


def _left(argv: list[str], extras: list[str]) -> list[tuple[int, str]]:
    """The tokens argparse did not take, each with its position in ``argv``."""
    out: list[tuple[int, str]] = []
    next_extra = 0
    for i, token in enumerate(argv):
        if next_extra < len(extras) and extras[next_extra] == token:
            out.append((i, token))
            next_extra += 1
    return out


def _usage(exc: argparse.ArgumentError) -> UsageError:
    """argparse's failure as the framework words it: an option that was given no value."""
    names = [part for part in (exc.argument_name or "").split("/") if part]
    if names and names[0].startswith("--"):
        return UsageError(f"option {names[0]} needs a value")
    return UsageError(str(exc))


@dataclass(frozen=True)
class _Collected:
    """What argparse made of the tokens: the raw value of every input that was given, and the root flags.

    Nothing is converted yet. ``invalid`` holds the values of switches that
    were spelled ``--flag=value`` with something that is not a boolean; each is
    reported when its flag is converted.
    """

    raw: dict[str, Any]
    invalid: dict[str, str]
    options: Options


def _argparse(command: Command, tokens: list[str]) -> tuple[dict[str, Any], list[str], _Prepared]:
    """Give ``tokens`` to argparse for ``command``: what it collected, what it left over, and how they were rewritten."""
    parser = Parser()
    _declare(parser, command)
    prepared = _rewrite(command, tokens)
    try:
        namespace, extras = parser.parse_known_intermixed_args(prepared.argv)
    except argparse.ArgumentError as exc:
        raise _usage(exc) from None
    return vars(namespace), extras, prepared


def _collect(command: Command, tokens: list[str]) -> _Collected:
    """Collect the tokens against ``command``. Raises ``UsageError`` for what argparse cannot take."""
    got, extras, prepared = _argparse(command, tokens)
    argv, end, invalid = prepared.argv, prepared.end, prepared.invalid

    #: argv position -> the position the line spelled it at: the way back after a rewrite.
    spelled = {at: line for at, line in prepared.places}
    words: list[str] = []
    scan: list[tuple[int, str]] = []
    for index, token in _left(argv, extras):
        if index == end:
            continue
        if index in spelled:
            words.append(token)
            continue
        if end is not None and end < index:
            # After ``--`` nothing is an option: what argparse left is a word of the
            # rest of the line, whether the line spelled it before or after the dash.
            words.append(token)
            continue
        if is_option(token):
            # An option word the command does not declare: a long one names the flag
            # it nearly was, a short one -- which has no suggestions to make -- is
            # still refused rather than quietly taken as a value of the variadic.
            scan.append((index, _unknown_option_here(command, token.partition("=")[0])))
            continue
        words.append(token)
    if prepared.off is not None:
        scan.append((prepared.off[0], f"{prepared.off[1].flag} is required and cannot be false"))
    if scan:
        raise UsageError(min(scan)[1])
    if words and not prepared.variadic:
        # A command without "the rest of the line" has no input a bare word could be:
        # with one, the words above are exactly that input.
        raise UsageError(_unexpected(command, words[0]))

    overrides: dict[str, str] = {}
    entries: list[Any] = got.get(SETS) or []
    for entry in entries:
        key, sep, value = str(entry).partition("=")
        if not sep or not key:
            raise UsageError(f"--set needs key=value, not {entry!r}")
        overrides[key] = value
    switches: set[str] = got.get(GLOBALS) or set()
    if prepared.variadic:
        # The words the line spelled for the variadic, in the order it spelled them:
        # argparse kept the first run and left the rest for the loop above. A word
        # that is missing from ``argv`` was dropped by the rewrite (a token that
        # belongs to the command's own options is spelled on differently), so the
        # line's own word is what counts.
        name = next(p.name for p in command.inputs if p.variadic)
        got[name] = [tokens[spelled[index]] if index in spelled else argv[index] for index in prepared.variadic]
    return _Collected(got, invalid, _options(switches, overrides))


def _value(param: Input, raw: list[str]) -> Any:
    if param.repeatable:
        item = item_type(param.type)
        return [convert(item, token, what=param.what, converter=param.convert) for token in raw]
    return convert(param.type, raw[-1], what=param.what, converter=param.convert)


def _flag(param: Input, value: Any, invalid: dict[str, str]) -> Any:
    """One option's value: a switch as argparse set it, anything else converted from its tokens."""
    if param.negatable:
        raw = invalid.get(param.name)
        return value if raw is None else convert(param.type, raw, what=param.what)
    if instance_of(value, list):
        return _value(param, list(cast("Sequence[str]", value)))
    return _value(param, [value])


def _convert(command: Command, collected: _Collected) -> dict[str, Any]:
    """The value of every input that was given, in the order the command declares them."""
    got = collected.raw
    values: dict[str, Any] = {}
    for p in command.inputs:
        if p.name not in got:
            continue
        if p.variadic:
            words: list[str] = [*cast("Sequence[str]", got[p.name])]
            values[p.name] = _value(p, words) if words else []
        elif p.positional:
            word: str = got[p.name]
            values[p.name] = _value(p, [word])
        else:
            values[p.name] = _flag(p, got[p.name], collected.invalid)
    return values


def probe(command: Command, tokens: list[str]) -> tuple[dict[str, Any], list[str]]:
    """What argparse collects from ``tokens`` and what it leaves over: completion's question, not a command run.

    Nothing is converted and nothing is reported. A line the parser refuses raises
    ``UsageError``, which completion reads as "nothing here".
    """
    got, extras, _ = _argparse(command, tokens)
    return got, extras


def parse(command: Command, tokens: list[str]) -> Parsed:
    """Parse ``tokens`` against ``command``. Raises ``UsageError`` (exit 2)."""
    collected = _collect(command, tokens)
    return Parsed(_convert(command, collected), collected.options)
