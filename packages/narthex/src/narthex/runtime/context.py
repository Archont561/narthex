"""The application context: what a handler and its dependencies can do besides their inputs.

``App(ctx=Ctx)`` names a subclass of ``AppContext``. The engine creates one
instance per invocation and injects it wherever a parameter is annotated with
it. Everything that writes or asks goes through the invocation's host, so the
same handler runs in a terminal and under MCP.
"""

from __future__ import annotations

import enum
import functools
import inspect
import re
import string
import sys
from collections import abc
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Generic,
    ParamSpec,
    TypeVar,
    cast,
)

from ..core.declarations.field import UNSET
from ..core.errors import NarthexError, StartupError, UsageError
from ..core.reflect import instance_of
from .models import ProgressEvent, PromptSpec
from .ports import Host  # noqa: TC001  # get_host is a reflected dependency

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine, Mapping, Sequence
    from datetime import datetime
    from pathlib import Path

    from ..app import App
    from ..core.origin import Origin
    from .invocation import Invocation

P = ParamSpec("P")
R = TypeVar("R")
E = TypeVar("E")
if sys.version_info >= (3, 13):
    SettingsT = TypeVar("SettingsT", default=Any)
else:  # ``default=`` is 3.13; on 3.11 and 3.12 the backport is the same object, spelled the same way
    from typing_extensions import TypeVar as _TypeVar

    SettingsT = _TypeVar("SettingsT", default=Any)


def get_host(ctx: AppContext[Any]) -> Host:
    """The host of this invocation: what ``Depends(get_host)`` provides.

    A command that needs the terminal itself, such as one that starts a server
    on the process's streams, asks for the host instead of reaching into the
    engine.
    """
    return ctx._i.host  # pyright: ignore[reportPrivateUsage]


def _options(options: Any) -> tuple[Any, ...]:
    """What ``ctx.pick`` offers: the members of an ``Enum`` class, or a sequence of values."""
    if instance_of(options, type) and issubclass(options, enum.Enum):
        members = tuple(options)
    elif isinstance(options, (str, bytes)) or not instance_of(options, abc.Sequence):
        raise TypeError("ctx.pick takes an Enum class or a sequence of options")
    else:
        members = tuple(options)
    if not members:
        raise TypeError("ctx.pick needs at least one option")
    return members


def _one_of(options: tuple[Any, ...], value: Any) -> Any:
    """The option ``value`` names: itself, or the value or the name of an ``Enum`` member."""
    for option in options:
        if option is value or option == value:
            return option
        if isinstance(option, enum.Enum) and (option.value == value or option.name == value):
            return option
    raise TypeError(f"ctx.pick: {value!r} is not one of the options")


class Console:
    """``ctx.console``: lines for a human, on stderr, laid out by the output of the app."""

    def __init__(self, inv: Invocation) -> None:
        self._inv = inv

    def print(self, *values: object, sep: str = " ", end: str = "\n") -> None:
        """Write one line to stderr."""
        self._inv.host.write(sep.join(str(value) for value in values) + end)

    def rule(self, title: str = "") -> None:
        """Write a horizontal rule, with an optional title."""
        inv = self._inv
        inv.host.write(inv.output.rule(title) + "\n")


class Progress:
    """The object ``ctx.progress(...)`` returns. It works with ``with`` and with ``async with``.

    Nothing on it is awaited: ``advance`` and ``label`` only change a counter and
    a string, and the engine redraws the line, throttled. With ``total`` the line
    is a bar, without one a spinner; on a stderr that is not a terminal nothing
    is drawn at all.
    """

    def __init__(self, inv: Invocation, label: str, total: int | None) -> None:
        self._inv = inv
        self._label = label
        self._total = total

    def __enter__(self) -> Progress:
        self._inv.host.progress(ProgressEvent("start", text=self._label, total=self._total))
        return self

    def __exit__(self, *exc: object) -> None:
        self._inv.host.progress(ProgressEvent("stop"))

    async def __aenter__(self) -> Progress:
        return self.__enter__()

    async def __aexit__(self, *exc: object) -> None:
        self.__exit__(*exc)

    def advance(self, n: int = 1) -> None:
        """Count ``n`` more units of work."""
        self._inv.host.progress(ProgressEvent("advance", amount=n))

    def label(self, text: str) -> None:
        """Change the text next to the bar or spinner."""
        self._inv.host.progress(ProgressEvent("label", text=text))


def _placeholders(text: str) -> list[str]:
    names: list[str] = []
    try:
        parsed = list(string.Formatter().parse(text))
    except ValueError as exc:
        raise StartupError([f"plan step {text!r}: {exc}"]) from None
    for _, field_name, _, _ in parsed:
        if field_name is None:
            continue
        if not field_name or field_name[0].isdigit():
            raise StartupError([f"plan step {text!r}: use named placeholders such as {{month}}"])
        root = re.split(r"[.\[]", field_name, maxsplit=1)[0]
        if root not in names:
            names.append(root)
    return names


def _fill(text: str, signature: inspect.Signature, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    try:
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return text.format_map(dict(bound.arguments))
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise NarthexError(f"plan step {text!r}: {exc}") from None


class Plan:
    """The steps a command declared under ``ctx.dry_run()``.

    ``@plan.step("close {month}")`` returns the function unchanged in a real
    run. In a dry run the body is not called: the step is recorded, its text
    filled from the call arguments, and the call returns ``None``. Use
    ``plan.astep`` for an ``async def`` step.
    """

    def __init__(self, ctx: AppContext[Any]) -> None:
        self._ctx = ctx
        self.steps: list[str] = []

    def step(self, text: str) -> Callable[[Callable[P, R]], Callable[P, R | None]]:
        """Declare a synchronous step. ``{name}`` placeholders are filled from the call arguments."""
        return self._wrap(text, is_async=False)

    def astep(self, text: str) -> Callable[[Callable[P, Coroutine[Any, Any, R]]], Callable[P, Coroutine[Any, Any, R | None]]]:
        """Declare an ``async def`` step."""
        return self._wrap(text, is_async=True)

    def _wrap(self, text: str, *, is_async: bool) -> Callable[[Callable[P, Any]], Callable[P, Any]]:
        def decorate(fn: Callable[P, Any]) -> Callable[P, Any]:
            try:
                signature = inspect.signature(fn)
            except (TypeError, ValueError) as exc:
                raise StartupError([f"plan step {text!r}: cannot read the signature of {fn!r} ({exc})"]) from None
            unknown = [name for name in _placeholders(text) if name not in signature.parameters]
            if unknown:
                raise StartupError([f"plan step {text!r}: no parameter named {', '.join(unknown)}"])
            if is_async:
                if not inspect.iscoroutinefunction(fn):
                    raise StartupError([f"plan step {text!r}: plan.astep needs an async def step"])

                @functools.wraps(fn)
                async def run_async(*args: Any, **kwargs: Any) -> Any:
                    if self._ctx.dry:
                        self.steps.append(_fill(text, signature, args, kwargs))
                        return None
                    return await fn(*args, **kwargs)

                return run_async
            if inspect.iscoroutinefunction(fn):
                raise StartupError([f"plan step {text!r}: plan.step needs a sync def step; use plan.astep"])

            @functools.wraps(fn)
            def run(*args: Any, **kwargs: Any) -> Any:
                if self._ctx.dry:
                    self.steps.append(_fill(text, signature, args, kwargs))
                    return None
                return fn(*args, **kwargs)

            return run

        return decorate


class DryRun:
    """What ``ctx.dry_run()`` returns: a context manager that yields the ``Plan``.

    When the outermost block exits in a dry run, the plan goes through the
    output channel: ``would ...`` lines in text mode, one
    ``{"dry_run": true, "steps": [...]}`` record under ``--json``.
    """

    def __init__(self, ctx: AppContext[Any]) -> None:
        self._ctx = ctx

    def __enter__(self) -> Plan:
        inv = self._invocation()
        inv.dry_depth += 1
        return inv.plan

    def __exit__(self, *exc: object) -> None:
        inv = self._invocation()
        inv.dry_depth -= 1
        if inv.dry_depth == 0 and inv.dry:
            inv.emit_plan()

    def _invocation(self) -> Invocation:
        return self._ctx._i  # pyright: ignore[reportPrivateUsage]

    async def __aenter__(self) -> Plan:
        return self.__enter__()

    async def __aexit__(self, *exc: object) -> None:
        self.__exit__(*exc)


class AppContext(Generic[SettingsT]):
    """The per-invocation context. Subclass it and pass the subclass as ``App(ctx=...)``.

    The subclass is constructed with no arguments, so it needs no ``__init__``
    of its own; per-invocation resources belong in ``Depends``.
    """

    #: The mark ``is_context`` reads, so that core never imports this class.
    __narthex_context__: ClassVar[bool] = True

    _inv: Invocation | None = None

    def _bind(self, inv: Invocation) -> None:
        self._inv = inv

    @property
    def _i(self) -> Invocation:
        if self._inv is None:
            raise RuntimeError("this context is not bound to an invocation")
        return self._inv

    @property
    def app(self) -> App[Any]:
        """The root application."""
        return self._i.root

    @property
    def command(self) -> str:
        """The full command path, as typed: ``myapp invoice close``."""
        return " ".join(self._i.node.path)

    @property
    def argv(self) -> tuple[str, ...]:
        """The tokens of this invocation."""
        return self._i.argv

    @property
    def env(self) -> Mapping[str, str]:
        """The environment the invocation sees."""
        return self._i.env

    @property
    def cwd(self) -> Path:
        """The working directory the invocation starts from."""
        return self._i.cwd

    @property
    def overrides(self) -> Mapping[str, str]:
        """The ``--set key=value`` settings of this invocation."""
        return self._i.options.overrides

    @property
    def settings(self) -> SettingsT:
        """The merged settings model (``None`` when the app has none)."""
        return cast("SettingsT", self._i.settings)

    @property
    def dry(self) -> bool:
        """True in a dry run (``--dry-run``, or ``dry_run: true`` on an MCP call)."""
        return self._i.options.dry_run

    @property
    def json(self) -> bool:
        """True when records are written as NDJSON."""
        return self._i.options.json

    @property
    def width(self) -> int:
        """The width to lay text out for: ``COLUMNS``, the terminal, or 80."""
        return self._i.host.width

    @property
    def color(self) -> bool:
        """True when styles may be written to stdout."""
        return self._i.host.color

    @property
    def clock(self) -> datetime:
        """The current time, as the app's clock says it: what a test fixes with ``run(clock=...)``."""
        return self._i.root.clock()

    @property
    def cancelled(self) -> bool:
        """True when the caller gave up on this invocation."""
        return self._i.host.cancelled

    @property
    def console(self) -> Console:
        """Lines for a human, on stderr."""
        return Console(self._i)

    @property
    def plan(self) -> Plan:
        """The plan of this invocation."""
        return self._i.plan

    @property
    def origins(self) -> tuple[Origin, ...]:
        """Where each input's value came from, in declaration order: a record with no value in it."""
        return tuple(self._i.origins)

    def origin(self, name: str) -> Origin:
        """Where the value of the input ``name`` came from.

        A ``UsageError`` names an input this command
        does not take: asking about a value that was never resolved is a
        mistake in the handler, and it should say so rather than return
        nothing.
        """
        for origin in self._i.origins:
            if origin.name == name:
                return origin
        taken = ", ".join(origin.name for origin in self._i.origins) or "no inputs"
        raise UsageError(f"{self._i.command.name} has no input {name!r}; it takes {taken}")

    def output(self, value: Any, *, columns: Sequence[str] | None = None, shape: Any = None) -> None:
        """Write one record: rendered for a human, or JSON under ``--json``.

        ``columns`` picks the columns of the built-in table for a list of
        mappings. ``shape`` states the type a renderer is looked up by, which an
        empty list or a mixed one cannot show.
        """
        self._i.emit(value, columns=columns, shape=shape)

    def render(self, value: Any) -> str:
        """The text this value would be written as in text mode."""
        return self._i.render_text(value)

    def render_template(self, name: str, /, *, value: Any, **context: Any) -> str:
        """Render an app template for a renderer function.

        The template receives ``value``, this invocation as ``ctx``, its output
        as ``out``, and any extra names passed in ``context``. Template lookup
        follows the directories of the apps the command runs under.
        """
        inv = self._i
        return inv.templates.render(name, value=value, ctx=self, out=inv.output, **context)

    def table(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[Any]],
        *,
        title: str | None = None,
        caption: str | None = None,
    ) -> str:
        """A table as text, laid out for this terminal: a title above its box, a caption as one row across it."""
        return self._i.output.table(columns, rows, title=title, caption=caption)

    def tree(self, value: Any) -> str:
        """A nested mapping or sequence as a tree."""
        return self._i.output.tree(value)

    def style(
        self,
        text: str,
        *,
        color: str | None = None,
        bold: bool = False,
        dim: bool = False,
        italic: bool = False,
        underline: bool = False,
    ) -> str:
        """Style text with ANSI sequences, or leave it alone when colour is off.

        ``color`` is a name (``red``, ``bright_cyan``, ...) or ``#rrggbb``.
        """
        return self._i.output.style(text, color=color, bold=bold, dim=dim, italic=italic, underline=underline)

    def ask(self, message: str, *, default: Any = UNSET, secret: bool = False) -> Any:
        """Ask for a line of text. Without a terminal the default is used, or it is an error.

        The answer is text: nothing converts it. Use ``pick`` to choose one
        of several values and ``confirm`` for a yes/no question.
        """
        spec = PromptSpec(
            label=message,
            kind="password" if secret else "text",
            what=f"answer to {message!r}",
            default=default,
            secret=secret,
        )
        return self._i.host.ask(spec)

    def pick(self, options: type[E] | Sequence[E], *, message: str | None = None, default: Any = UNSET) -> E:
        """Let the user choose one of ``options``: an ``Enum`` class or any sequence of values.

        ``message`` heads the list; by default it is the name of the enum, or
        ``Choose``. The answer may be the number of a row or what the row
        shows: an enum member's value or name. The result is the option itself,
        so ``ctx.pick(State)`` is a ``State``.

        Without a terminal the ``default`` is used, or it is a usage error.
        ``default`` may be a member or the value or the name of one.
        """
        members = _options(options)
        name = getattr(options, "__name__", None)
        label = message or (name if isinstance(name, str) else "Choose")
        spec = PromptSpec(
            label=label,
            kind="select",
            what=f"answer to {label!r}",
            choices=members,
            default=UNSET if default is UNSET else _one_of(members, default),
        )
        return cast("E", self._i.host.ask(spec))

    def confirm(self, message: str, *, default: bool = False) -> bool:
        """Ask a yes/no question. True under ``--yes`` and in a dry run; an error without a terminal."""
        inv = self._i
        if inv.options.dry_run or inv.options.yes:
            return True
        return inv.host.confirm(message, default=default)

    def dry_run(self) -> DryRun:
        """Open a plan block; see ``Plan`` and ``DryRun``."""
        return DryRun(self)

    def progress(self, label: str, *, total: int | None = None) -> Progress:
        """A progress line on stderr; see ``Progress``."""
        return Progress(self._i, label, total)
