"""The host: where the engine meets the terminal.

Prompts, confirmations, console lines and progress all go through a host, so the
engine never touches a terminal itself and an MCP server can put its own host in
its place. The CLI host is the only code here that reads or writes a stream, and
everything it writes to stderr is laid out by Rich: one console for the prompts
and the console lines, one progress display for the bars and the spinners.

The host is the terminal: its streams, its width, its colour, the console above its
progress lines. The question put to a person is its own module,
``Interaction``, which the host builds on first use
and hands every question to.
"""

from __future__ import annotations

import os
import time
from contextlib import suppress
from typing import TYPE_CHECKING, Any, TextIO

from ..core.conversion.builtins import TRUE
from ..utils import isatty
from .interaction import Interaction

if TYPE_CHECKING:
    from collections.abc import Mapping

    from rich.console import Console
    from rich.progress import Progress, TaskID

    from .models import ProgressEvent, PromptSpec

REDRAW_SECONDS = 0.1


def _truthy(value: str | None) -> bool:
    return value is not None and value.strip().lower() in TRUE


def _width(stream: Any, env: Mapping[str, str]) -> int:
    """The width to lay text out for on ``stream``: ``COLUMNS``, else the terminal's, else 80."""
    columns = env.get("COLUMNS")
    if columns is not None and columns.isdigit() and int(columns) > 0:
        return int(columns)
    if isatty(stream):
        try:
            return os.get_terminal_size(stream.fileno()).columns
        except (OSError, ValueError, AttributeError):
            pass
    return 80


def _color(stream: Any, env: Mapping[str, str], no_color: bool) -> bool:
    """True when ANSI styles may be written to ``stream``: a terminal that takes them, and nothing that says no."""
    if no_color or "NO_COLOR" in env or env.get("TERM") == "dumb":
        return False
    if _truthy(env.get("FORCE_COLOR")):
        return True
    return isatty(stream)


def _unicode(stream: Any) -> bool:
    """True when box-drawing characters may be written to ``stream``: it is UTF-encoded."""
    encoding = getattr(stream, "encoding", None) or ""
    return encoding.lower().startswith("utf")


def _progress(console: Console, *, total: int | None) -> Progress:
    """The Rich progress of one line: a bar with its count when the work has a total, a spinner when it has none.

    The line is transient: it is gone when it stops. Nothing is redirected:
    the host writes to its own streams.
    """
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

    if total is not None:
        columns: list[Any] = [
            BarColumn(bar_width=24),
            TextColumn("{task.completed}/{task.total}", markup=False),
            TextColumn("{task.description}", markup=False),
        ]
    else:
        columns = [
            SpinnerColumn(spinner_name="dots" if _unicode(console.file) else "line"),
            TextColumn("{task.description}", markup=False),
        ]
    return Progress(
        *columns,
        console=console,
        transient=True,
        redirect_stdout=False,
        redirect_stderr=False,
        refresh_per_second=1 / REDRAW_SECONDS,
    )


class TerminalHost:
    """The CLI host: prompts on a terminal, console and progress on stderr, records on stdout."""

    def __init__(
        self,
        *,
        stdin: TextIO,
        stdout: TextIO,
        stderr: TextIO,
        env: Mapping[str, str],
        interactive: bool | None = None,
        tty: bool | None = None,
    ) -> None:
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._env = env
        self._forced = interactive
        self._tty = tty
        self._no_input = False
        self._no_color = False
        self._console: Console | None = None
        self._interaction: Interaction | None = None
        #: The progress lines, outermost first: the display and the task of each.
        self._bars: list[tuple[Progress, TaskID]] = []
        self._paused = False
        self._last_flush = 0.0

    @property
    def stdout(self) -> TextIO | None:
        """Where records are written, or ``None`` when the caller only wants them collected."""
        return self._stdout

    @property
    def stderr(self) -> TextIO:
        """Where console lines, prompts, progress and failures are written."""
        return self._stderr

    @property
    def stdin(self) -> TextIO:
        """What prompts are read from, and what a command that wraps a tool passes on."""
        return self._stdin

    @property
    def streams(self) -> tuple[TextIO, TextIO, TextIO]:
        """``(stdin, stdout, stderr)``: what a server run by a command reads and writes."""
        return self._stdin, self._stdout, self._stderr

    @property
    def interactive(self) -> bool:
        """True when a human can be asked: stdin and stderr are terminals, and nothing said otherwise."""
        if self._forced is not None:
            return self._forced
        if self._no_input or _truthy(self._env.get("NARTHEX_NO_INPUT")):
            return False
        return isatty(self._stdin) and isatty(self._stderr)

    @property
    def cancelled(self) -> bool:
        """False: a terminal is never given up on by its caller."""
        return False

    @property
    def width(self) -> int:
        """The width to lay text out for: ``COLUMNS``, else the terminal's, else 80."""
        return _width(self._stdout, self._env)

    @property
    def color(self) -> bool:
        """True when ANSI styles may be written to stdout: a terminal that takes them, and nothing that says no."""
        return _color(self._stdout, self._env, self._no_color)

    @property
    def unicode(self) -> bool:
        """True when box-drawing characters may be written: stdout is UTF-encoded."""
        return _unicode(self._stdout)

    @property
    def tty(self) -> bool:
        """True when a human reads stdout: false for a pipe, a file, or a test's ``StringIO``.

        A caller may say so instead of having it sniffed -- ``run(..., tty=True)``
        in a test -- because a ``StringIO`` is not a terminal and a test that
        asserts what a person sees needs one to be.
        """
        if self._tty is not None:
            return self._tty
        return isatty(self._stdout)

    @property
    def console(self) -> Console:
        """The Rich console of stderr: what prompts, console lines and progress are drawn with."""
        if self._console is None:
            from rich.console import Console

            stderr = self._stderr
            self._console = Console(
                file=stderr,
                width=_width(stderr, self._env),
                no_color=not _color(stderr, self._env, self._no_color),
                force_terminal=isatty(stderr),
                markup=False,
                emoji=False,
                highlight=False,
            )
        return self._console

    def configure(self, *, no_input: bool, no_color: bool) -> None:
        """Apply the root switches: never prompt, and write no styles."""
        self._no_input = no_input
        self._no_color = no_color
        self._console = None

    @property
    def _question(self) -> Interaction:
        """The question put to a person on this terminal. Built once: a prompt reads the same streams."""
        if self._interaction is None:
            self._interaction = Interaction(
                console=self.console,
                stdin=self._stdin,
                stderr=self._stderr,
                interactive=self.interactive,
                pause=self._pause,
                resume=self._resume,
            )
        return self._interaction

    def ask(self, spec: PromptSpec) -> Any:
        """The answer to ``spec``: typed on the terminal, else its default, else a usage error."""
        return self._question.ask(spec)

    def confirm(self, message: str, *, default: bool = False) -> bool:
        """Ask ``message`` on the terminal and return the answer; a usage error when there is none to ask."""
        return self._question.confirm(message, default=default)

    def write(self, text: str) -> None:
        """Write ``text`` to stderr at once, above any progress line."""
        self.flush(force=True)
        console = self.console
        console.print(text, end="")
        console.file.flush()

    def progress(self, event: ProgressEvent) -> None:
        """Show ``event`` as a progress line on stderr for as long as the command runs."""
        if event.kind == "start":
            if not isatty(self._stderr):
                return
            self._paused = False
            if self._bars:
                self._bars[-1][0].stop()  # only one line is ever drawn: the innermost
            line = _progress(self.console, total=event.total)
            line.start()
            self._bars.append((line, line.add_task(event.text or "", total=event.total)))
            return
        if not self._bars:
            return
        line, task = self._bars[-1]
        match event.kind:
            case "advance":
                line.update(task, advance=event.amount)
            case "label":
                if event.text:
                    line.update(task, description=event.text)
            case "stop":
                line.stop()
                self._bars.pop()
                self._paused = False
                if self._bars:
                    self._bars[-1][0].start()

    def _pause(self) -> None:
        """Take the progress line off the terminal while something else is written or asked."""
        if self._bars and not self._paused:
            self._bars[-1][0].stop()
            self._paused = True

    def _resume(self) -> None:
        """Draw the progress line again after what was written or asked."""
        if self._bars and self._paused:
            self._bars[-1][0].start()
            self._paused = False

    def flush(self, *, force: bool = False) -> None:
        """Flush stdout: at once when ``force`` is set, else now and then."""
        now = time.monotonic()
        if force or now - self._last_flush >= REDRAW_SECONDS:
            self._last_flush = now
            with suppress(BrokenPipeError, ValueError):
                self._stdout.flush()

    def finish(self) -> None:
        """Leave the terminal clean: stop the progress lines and flush."""
        for line, _ in reversed(self._bars):
            line.stop()
        self._bars.clear()
        self._paused = False
        self.flush(force=True)
