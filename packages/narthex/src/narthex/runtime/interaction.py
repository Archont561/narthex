"""The interaction: one question put to a person on a terminal, and the answer that comes back.

A ``PromptSpec`` is what the engine needs to know: which
input is missing, or what ``ctx.ask`` and ``ctx.pick`` were given. ``Interaction``
is what turns it into a prompt, reads the line, converts it to the input's type, applies
the field's rule, and asks again when the answer will not do — at most
``MAX_ATTEMPTS`` times, and never on a terminal that is not there.

Everything it writes goes through the host's console, and the progress line is taken off
the terminal while the question stands. The host keeps the terminal; this keeps the
question.
"""

from __future__ import annotations

import enum
import re
from typing import TYPE_CHECKING, Any, TextIO, cast

from ..core.conversion import convert, validate
from ..core.conversion.builtins import FALSE, TRUE
from ..core.declarations.field import UNSET
from ..core.errors import UsageError
from ..core.reflect import instance_of
from .models import PromptSpec

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from rich.console import Console

#: How many times a question is put before an answer that will not do is a usage error.
MAX_ATTEMPTS = 3

#: What the word a confirmation is answered with means; ``None`` for a word that is neither.
_YES_NO: dict[str, bool] = {
    **{word: True for word in (*TRUE, "y")},
    **{word: False for word in (*FALSE, "n")},
}


class _Retry(Exception):
    """The answer was not usable; ask again."""


def _show(value: Any) -> str:
    """What a choice or a default is written as: a member's value, a list as its items."""
    if instance_of(value, (list, tuple, set, frozenset)):
        return ", ".join(_show(item) for item in cast("Sequence[Any]", value))
    return str(getattr(value, "value", value))


def prompt_text(spec: PromptSpec) -> str:
    """What a prompt writes before its answer is typed: the label, the choices to pick from, and the default."""
    hint = "" if spec.default is UNSET or spec.default is None else f" [{_show(spec.default)}]"
    match spec.kind:
        case "confirm":
            return f"{spec.label} [{'Y/n' if spec.default is True else 'y/N'}]: "
        case "select" | "checkbox":
            lines = [
                spec.label,
                *(f"  {index}) {_show(choice)}" for index, choice in enumerate(spec.choices or (), 1)),
            ]
            tail = "Choose numbers or values, separated by commas" if spec.kind == "checkbox" else "Choose"
            return "\n".join(lines) + f"\n{tail}{hint}: "
        case "lines":
            return f"{spec.label} (one per line, an empty line ends the list){hint}:\n"
        case _:
            return f"{spec.label}{hint}: "


def _matches(choice: Any, token: str) -> bool:
    """True when ``token`` names this choice: what it prints as, or an enum member's value or name."""
    if str(choice) == token:
        return True
    return isinstance(choice, enum.Enum) and (str(choice.value) == token or choice.name == token)


class Interaction:
    """A question on a terminal: its prompt, its answer line, and the checks the answer must pass.

    Built with what a question needs of the host: its console, its standard input, the
    stream a hidden answer blanks its echo on, the host's width, and the two hooks that
    take the progress line off the terminal while the question stands.
    """

    def __init__(
        self,
        *,
        console: Console,
        stdin: TextIO,
        stderr: TextIO,
        interactive: bool,
        pause: Callable[[], None],
        resume: Callable[[], None],
    ) -> None:
        self._console = console
        self._stdin = stdin
        self._stderr = stderr
        self._interactive = interactive
        self._pause = pause
        self._resume = resume

    def ask(self, spec: PromptSpec) -> Any:
        """The answer to ``spec``: typed on the terminal, else its default, else a usage error."""
        if not self._interactive and spec.default is not UNSET:
            return spec.default
        if not self._interactive:
            raise UsageError(f"missing {spec.what}")
        for attempt in range(MAX_ATTEMPTS):
            self._pause()
            try:
                return self._answer(spec)
            except _Retry as exc:
                if attempt == MAX_ATTEMPTS - 1:
                    raise UsageError(str(exc)) from None
                self.write(f"{exc}\n")
            finally:
                self._resume()
        raise AssertionError("unreachable")

    def confirm(self, message: str, *, default: bool = False) -> bool:
        """Ask ``message`` and return the answer; a usage error when there is no terminal to ask on."""
        if not self._interactive:
            raise UsageError(f"{message}: there is no terminal to ask; pass --yes")
        return bool(self.ask(PromptSpec(label=message, kind="confirm", what="confirmation", default=default)))

    def write(self, text: str) -> None:
        """Write ``text`` to the console, with the progress line off the terminal while it is written."""
        self._pause()
        try:
            self._console.print(text, end="", markup=False, highlight=False, soft_wrap=True)
        finally:
            self._resume()

    def _answer(self, spec: PromptSpec) -> Any:
        """Put ``spec`` and read what came back: a line, a list of lines, or a yes."""
        self._show(spec)
        if spec.kind == "lines":
            lines = [self._line(False)]
            while lines[-1] != "":
                lines.append(self._line(False))
            lines.pop()
            if not lines and spec.default is not UNSET:
                return spec.default
            if not lines:
                raise _Retry(f"{spec.what} is required")
            return self._check(spec, [self._convert(spec, line) for line in lines])
        raw = self._line(spec.secret)
        match spec.kind:
            case "confirm":
                low = raw.strip().lower()
                if not low and spec.default is not UNSET:
                    return spec.default
                if not low:
                    raise _Retry(f"{spec.what} needs yes or no")
                answer = _YES_NO.get(low)
                if answer is None:
                    raise _Retry(f"{raw.strip()!r} is not yes or no")
                return answer
            case "select" | "checkbox":
                return self._check(spec, self._members(spec, self._choose(spec, raw)))
            case _:
                text = raw if spec.kind == "password" else raw.strip()
                if not text and spec.default is not UNSET:
                    return spec.default
                if not text:
                    raise _Retry(f"{spec.what} is required")
                return self._check(spec, self._convert(spec, text))

    @staticmethod
    def _convert(spec: PromptSpec, text: str) -> Any:
        try:
            return convert(spec.type, text, what=spec.what, converter=spec.convert)
        except UsageError as exc:
            raise _Retry(str(exc)) from None

    @staticmethod
    def _check(spec: PromptSpec, value: Any) -> Any:
        try:
            return validate(value, what=spec.what, validator=spec.validate)
        except UsageError as exc:
            raise _Retry(str(exc)) from None

    @staticmethod
    def _members(spec: PromptSpec, chosen: Any) -> Any:
        """A select offers the values of an ``Enum`` input; the handler is handed the members."""
        kind = spec.type
        if not (isinstance(kind, type) and issubclass(kind, enum.Enum)):
            return chosen
        if spec.kind == "checkbox":
            return [Interaction._member(kind, item, spec.what) for item in cast("list[Any]", chosen)]
        return Interaction._member(kind, chosen, spec.what)

    @staticmethod
    def _member(kind: Any, value: Any, what: str) -> Any:
        if isinstance(value, kind):
            return value
        try:
            return convert(kind, str(value), what=what)
        except UsageError as exc:
            raise _Retry(str(exc)) from None

    def _choose(self, spec: PromptSpec, raw: str) -> Any:
        """The choices ``raw`` names, by number or by what they print as."""
        choices = spec.choices or ()
        text = raw.strip()
        if not text and spec.default is not UNSET:
            return list(spec.default) if spec.kind == "checkbox" else spec.default
        if not text:
            raise _Retry(f"{spec.what} is required")
        tokens = [token for token in re.split(r"[,\s]+", text) if token] if spec.kind == "checkbox" else [text]
        picked: list[Any] = []
        for token in tokens:
            if token.isdigit() and 1 <= int(token) <= len(choices):
                picked.append(choices[int(token) - 1])
                continue
            match = next((choice for choice in choices if _matches(choice, token)), None)
            if match is None:
                raise _Retry(f"{token!r} is not one of {', '.join(_show(choice) for choice in choices)}")
            picked.append(match)
        return picked if spec.kind == "checkbox" else picked[0]

    def _show(self, spec: PromptSpec) -> None:
        self._console.print(prompt_text(spec), end="")
        self._console.file.flush()

    def _line(self, secret: bool) -> str:
        if secret:
            return self._secret_line()
        line = self._stdin.readline()
        return line.rstrip("\r\n")

    def _secret_line(self) -> str:
        """A line typed with its echo off where the terminal allows it."""
        try:
            import termios

            fd = self._stdin.fileno()
            saved = termios.tcgetattr(fd)
        except Exception:
            return self._stdin.readline().rstrip("\r\n")
        try:
            new = termios.tcgetattr(fd)
            new[3] &= ~termios.ECHO
            termios.tcsetattr(fd, termios.TCSADRAIN, new)
            line = self._stdin.readline()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)
            self._stderr.write("\n")
            self._stderr.flush()
        return line.rstrip("\r\n")
