"""The protocols of the runtime: what the engine needs from the world around it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, TextIO

if TYPE_CHECKING:
    from .models import ProgressEvent, PromptSpec


class Host(Protocol):
    """What the engine needs from the world around it."""

    @property
    def stdout(self) -> TextIO | None:
        """Where records are written, or ``None`` when the caller only wants them collected."""
        ...

    @property
    def stderr(self) -> TextIO:
        """Where console lines, prompts, progress and failures are written."""
        ...

    @property
    def stdin(self) -> TextIO:
        """What prompts are read from -- and what a command that wraps another tool passes on."""
        ...

    @property
    def interactive(self) -> bool:
        """True when a human can be asked for a value."""
        ...

    @property
    def cancelled(self) -> bool:
        """True when the caller gave up on this invocation."""
        ...

    @property
    def width(self) -> int:
        """The width to lay text out for."""
        ...

    @property
    def color(self) -> bool:
        """True when ANSI styles may be written to stdout."""
        ...

    @property
    def tty(self) -> bool:
        """True when a human reads stdout; false for a pipe, a file, or a test's buffer."""
        ...

    @property
    def unicode(self) -> bool:
        """True when box-drawing characters may be written to stdout."""
        ...

    def configure(self, *, no_input: bool, no_color: bool) -> None:
        """Apply the root switches that change what the host does."""

    def ask(self, spec: PromptSpec) -> Any:
        """Answer ``spec``; raise ``UsageError`` when it cannot be answered.

        A host applies ``spec.convert`` and ``spec.validate`` to what it reads,
        so that it can refuse an answer and ask again.
        """

    def confirm(self, message: str, *, default: bool = False) -> bool:
        """Ask a yes/no question."""
        ...

    def write(self, text: str) -> None:
        """Write a console line."""

    def progress(self, event: ProgressEvent) -> None:
        """Report a change to the progress line."""

    def flush(self, *, force: bool = False) -> None:
        """Flush stdout, throttled unless ``force``."""

    def finish(self) -> None:
        """Leave the terminal clean: clear the progress line and flush."""
