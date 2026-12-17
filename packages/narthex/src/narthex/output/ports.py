"""The protocol of the output: what lays out the text a human reads.

A port names what the framework needs of something, not what it is. Nothing
here imports the modules that implement the ports at run time, so any module
can import a port without creating a cycle.

An app has one ``Output``, ``App(..., output=...)``: the engine binds it
to the terminal of each invocation and asks it for the built-in view of a
value, a table, a tree, styled text, a rule and the help. The blocks a template
asks for are asked of it too: a panel, columns, padding, alignment, Markdown
and highlighted code. What an output returns is text, and ``--json`` and MCP
never ask it for anything. The one narthex ships is ``RichOutput`` of
``narthex.output.rich``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Sequence


class Terminal(Protocol):
    """What text is laid out for: how wide it may be, whether it takes colour, whether it takes Unicode."""

    @property
    def width(self) -> int:
        """The width to lay text out for."""
        ...

    @property
    def color(self) -> bool:
        """True when styles may be written."""
        ...

    @property
    def unicode(self) -> bool:
        """True when box-drawing characters may be written to it."""
        ...

    @property
    def tty(self) -> bool:
        """True when a human is reading it: false for a pipe, a file, or a test's StringIO.

        What a value is *drawn* as turns on this and not on ``color``: a pipe
        still gets ``--json`` if it asked, but a table drawn for a person is
        unreadable to the next program in the pipe.
        """
        ...


class Output(Protocol):
    """What an app's text is laid out with.

    ``App(..., output=RichOutput())`` is what every app has; another one is
    given for an app that lays its text out itself.
    """

    def for_terminal(self, terminal: Terminal) -> Output:
        """The output for one invocation on ``terminal``: what the engine keeps and asks."""
        ...

    def view(self, value: Any, *, columns: Sequence[str] | None = None) -> str:
        """The built-in view of a value: a record as fields, a sequence as a table or lines, a scalar as it is."""
        ...

    def table(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[Any]],
        *,
        title: str | None = None,
        caption: str | None = None,
    ) -> str:
        """A table as text: its columns, its rows, an optional title above it and an optional caption row inside it.

        The title is a line above the box; the caption is the first row of the
        table itself, above the header and ruled off from it, in the style of
        the header. It is one row across the whole table, not a cell of its
        first column: no column divider cuts through it.
        """
        ...

    def tree(self, value: Any) -> str:
        """A nested mapping or sequence as a tree."""
        ...

    def help(self, text: str) -> str:
        """The help text of a node as the terminal takes it, ending with a newline."""
        ...

    def rule(self, title: str = "") -> str:
        """A horizontal rule across the terminal, with an optional title."""
        ...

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
        """``text`` with ANSI sequences for the styles asked for, or as it is when the terminal takes no colour.

        ``color`` is a name (``red``, ``bright_cyan``, ...) or ``#rrggbb``.
        """
        ...

    def panel(self, text: str, *, title: str | None = None) -> str:
        """``text`` in a box across the terminal, with an optional title on its top edge."""
        ...

    def columns(self, items: Sequence[str]) -> str:
        """Several texts side by side, as many to a line as the terminal takes."""
        ...

    def padding(self, text: str, *, size: int = 1) -> str:
        """``text`` with ``size`` blank columns on either side and ``size`` blank lines above and below."""
        ...

    def align(self, text: str, *, where: str = "left", width: int | None = None) -> str:
        """``text`` aligned ``where`` (``left``, ``center`` or ``right``) in a field of ``width`` columns, the terminal's by default."""
        ...

    def markdown(self, text: str) -> str:
        """Markdown source as laid-out text: headings, lists, emphasis, quotes, rules and code blocks."""
        ...

    def syntax(self, code: str, *, lexer: str = "text", line_numbers: bool = False) -> str:
        """Source code as text, highlighted when the terminal takes colour.

        ``lexer`` is the name of a Pygments lexer, such as ``python``, ``json`` or ``bash``.
        """
        ...
