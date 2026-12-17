"""``RichOutput``: the text a human reads, laid out by Rich.

Rich is the console renderer of narthex: every table, tree, record, rule,
panel, progress line and help text is drawn by it, and nothing else writes to a
terminal. ``App(..., output=...)`` takes another ``Output``
for an app that lays its text out itself.

The boundary does not move: an output still returns text, ``--json`` and MCP
still never ask it for anything, and nothing in the data is read as markup or
as an emoji shortcode. Markdown is the one thing that is read as what it is:
``RichOutput.markdown`` lays out the source it is given.

Rich is imported when the first text is laid out, so an app that prints nothing
does not pay for it.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING, Any, cast

from ..core.errors import NarthexError
from ..core.reflect import instance_of
from .blocks import Blocks
from .shapes import as_mapping, inline, scalar

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from rich.console import Console, RenderableType
    from rich.tree import Tree as RichTree

    from .ports import Terminal


class _AsciiStream(io.StringIO):
    """The stream of a console for a terminal without Unicode: Rich then draws its guides and boxes in ASCII."""

    encoding = "ascii"


def _is_number(text: str) -> bool:
    """Whether a cell's text is a number; such a column is right-aligned."""
    try:
        float(text)
    except ValueError:
        return False
    return True


def _entries(value: Any) -> list[tuple[str | None, Any]]:
    """The children of one node as ``(label, value)``; the items of a sequence have no label."""
    mapping = as_mapping(value)
    if mapping is not None:
        return [(str(key), item) for key, item in mapping.items()]
    if instance_of(value, (list, tuple, set, frozenset)):
        return [(None, item) for item in cast("list[Any]", value)]
    return [(None, value)]


def _names(records: list[Mapping[str, Any]], columns: Sequence[str] | None) -> list[str]:
    """The columns of a table of records: the given ones, or every key that any record has."""
    if columns is not None:
        return [str(column) for column in columns]
    names: list[str] = []
    for record in records:
        for key in record:
            if key not in names:
                names.append(key)
    return names


def _drawn(console: Console, renderable: RenderableType) -> list[str]:
    """What ``console`` draws ``renderable`` as, one entry per line, its trailing blanks trimmed."""
    with console.capture() as captured:
        console.print(renderable, end="")
    text = captured.get().removesuffix("\n")
    return [line.rstrip() for line in text.split("\n")] if text else []


def _captioned(
    console: Console,
    grid: Callable[..., RenderableType],
    rows: list[list[Any]],
    columns: list[str],
    count: int,
    title: str | None,
    caption: str,
    *,
    unicode: bool,
) -> RenderableType:
    """The grid under a caption: one row across the whole table, never a cell of its first column.

    Rich has no cell that spans columns, so the caption is drawn as a table of
    one cell, as wide as the grid below it (or wider, when the caption is
    longer than every column together), and the bottom edge of that one row
    becomes the top rule of the grid: the column dividers begin below the
    caption. The caption keeps its bold through the join, because the pieces
    are handed back as ANSI text, not re-laid out.
    """
    from rich import box
    from rich.table import Table as RichTable
    from rich.text import Text

    edge = box.SQUARE if unicode else box.ASCII
    body = _drawn(console, grid(rows, columns, count)) if count else []
    wanted = Text(caption).cell_len + 4
    widest = max([Text.from_ansi(line).cell_len for line in body], default=0)
    target = min(max(wanted, widest), console.width)
    if count and target > widest:
        body = _drawn(console, grid(rows, columns, count, width=target))
        widest = max([Text.from_ansi(line).cell_len for line in body], default=0)
    strip = RichTable(
        box=edge,
        show_header=False,
        width=widest or target,
        title=title,
        title_style="bold",
        title_justify="left",
    )
    strip.add_column(Text(""))
    strip.add_row(Text(caption, style="bold"))
    head = _drawn(console, strip)
    if not body:
        return Text.from_ansi("\n".join(head))
    middle = head[-1][1:-1]
    divider = "|" + middle + "|" if not unicode else "\u251c" + middle + "\u2524"
    return Text.from_ansi("\n".join([*head[:-1], divider, *body[1:]]))


class RichOutput(Blocks):
    """The output that lays text out with Rich: one console for the terminal of one invocation.

    Bound to no terminal it is only a template: ``for_terminal`` makes the
    one the engine uses, and its console is built when the first text is laid
    out. A table is Rich's, with its header in bold, its numeric columns on the
    right and its title above it; a tree is Rich's; a record is a grid of
    ``key: value``; long text is wrapped to the terminal.

    The blocks a renderer function's template asks for are Rich's too;
    ``Blocks`` draws them on the same console: a
    panel is a box across the
    terminal with its title in bold on the top edge, columns are laid out as
    many to a line as fit, and code is highlighted when the terminal takes
    colour. Nothing is written for nothing: every block of an empty text is
    empty.
    """

    def __init__(self, terminal: Terminal | None = None) -> None:
        self._terminal = terminal
        self._console: Console | None = None

    def for_terminal(self, terminal: Terminal) -> RichOutput:
        """The output for one invocation on ``terminal``."""
        return RichOutput(terminal)

    @property
    def _unicode(self) -> bool:
        """True when box-drawing characters may be written."""
        return self._terminal is None or self._terminal.unicode

    @property
    def console(self) -> Console:
        """The console of this output: as wide as the terminal, with colour only when the terminal takes it."""
        if self._console is None:
            terminal = self._terminal
            if terminal is None:
                raise NarthexError(
                    "this RichOutput is bound to no terminal",
                    hint="an app binds one with App(..., output=RichOutput())",
                )
            from ..extras import require  # names narthex[rich] when Rich is absent

            self._console = require("rich.console").Console(
                file=io.StringIO() if terminal.unicode else _AsciiStream(),
                width=max(1, terminal.width),
                no_color=not terminal.color,
                force_terminal=terminal.color,
                markup=False,
                emoji=False,
                highlight=False,
            )
        return cast("Console", self._console)

    def _capture(self, renderable: RenderableType, *, soft_wrap: bool = False, trim: bool = False) -> str:
        """What the console writes for ``renderable``, without the newline that would end it."""
        console = self.console
        with console.capture() as captured:
            console.print(renderable, end="", soft_wrap=soft_wrap)
        text = captured.get().removesuffix("\n")
        return "\n".join(line.rstrip() for line in text.split("\n")) if trim else text

    def view(self, value: Any, *, columns: Sequence[str] | None = None) -> str:
        """The built-in view of a value: a record as fields, a sequence as a table or lines, a scalar as it is, unwrapped."""
        if value is None:
            return ""
        text = scalar(value)
        return text if text is not None else self._capture(self._value(value, columns), trim=True)

    def table(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[Any]],
        *,
        title: str | None = None,
        caption: str | None = None,
    ) -> str:
        """A table as text: its columns, its rows, an optional title above it and an optional caption row inside it.

        The caption is one row across the whole table, above the header; the
        title is a line above the box.
        """
        if not columns and not rows and not caption:
            return ""
        body = [[value for value in row] for row in rows]
        return self._capture(self._table(body, [str(c) for c in columns], title, caption or None), trim=True)

    def tree(self, value: Any) -> str:
        """A nested mapping or sequence as a tree."""
        from rich.text import Text
        from rich.tree import Tree as RichTree

        root = RichTree(Text(""), hide_root=True)
        self._branch(root, None, value)
        return self._capture(root, trim=True)

    def help(self, text: str) -> str:
        """The help text laid out for the terminal: as it is, wrapped to its width."""
        from rich.text import Text

        return self._capture(Text(text), trim=True) + "\n"

    def rule(self, title: str = "") -> str:
        """A horizontal rule across the terminal, with an optional title at its start."""
        from rich.rule import Rule

        return self._capture(Rule(title, align="left"), trim=True)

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
        """``text`` with the ANSI sequences of the styles asked for, or as it is when the terminal takes no colour.

        ``color`` is a name Rich knows (``red``, ``bright_cyan``, ...) or ``#rrggbb``; a
        colour that is neither is left out. The text is never wrapped.
        """
        from rich.color import Color, ColorParseError
        from rich.style import Style
        from rich.text import Text

        tint = None
        if color is not None:
            try:
                Color.parse(color)
            except ColorParseError:
                pass
            else:
                tint = color
        style = Style(color=tint, bold=bold, dim=dim, italic=italic, underline=underline)
        return self._capture(Text(text, style=style), soft_wrap=True)

    def _value(self, value: Any, columns: Sequence[str] | None) -> RenderableType:
        """What one value is drawn as: text, a sequence, a record, or what it says it is."""
        from rich.text import Text

        text = scalar(value)
        if text is not None:
            return Text(text)
        if instance_of(value, (list, tuple, set, frozenset)):
            return self._sequence(cast("list[Any]", value), columns)
        mapping = as_mapping(value)
        if mapping is not None:
            return self._record(mapping, columns)
        return Text(str(value))

    def _sequence(self, items: list[Any], columns: Sequence[str] | None) -> RenderableType:
        """A sequence: records as a table with a header, rows as a table without one, scalars as lines, anything else as itself."""
        from rich.console import Group
        from rich.text import Text

        if not items:
            return Group()
        records = [as_mapping(item) for item in items]
        if all(record is not None for record in records):
            found = [record for record in records if record is not None]
            names = _names(found, columns)
            return self._table([[record.get(name) for name in names] for record in found], names)
        if all(scalar(item) is not None for item in items):
            return Group(*[Text(scalar(item) or "") for item in items])
        if all(isinstance(item, (list, tuple)) for item in items):
            return self._table([[value for value in item] for item in items], [])
        return Group(*[self._value(item, columns) for item in items])

    def _record(self, mapping: Mapping[str, Any], columns: Sequence[str] | None) -> RenderableType:
        """A record as a grid of ``key: value``, the key in bold; a nested record, list or text sits in the value's place."""
        from rich.table import Table as RichTable
        from rich.text import Text

        grid = RichTable.grid(padding=(0, 1))
        grid.add_column(style="bold", overflow="fold")
        grid.add_column(overflow="fold")
        for key, item in mapping.items():
            grid.add_row(Text(f"{key}:"), self._field(item, columns))
        return grid

    def _field(self, item: Any, columns: Sequence[str] | None) -> RenderableType:
        """What the value of one key is drawn as: text, a nested record, a list, or a one-line form."""
        from rich.text import Text

        text = scalar(item)
        if text is not None:
            return Text(text)
        nested = as_mapping(item)
        if nested is not None:
            return self._record(nested, columns)
        if instance_of(item, (list, tuple, set, frozenset)):
            return self._sequence(cast("list[Any]", item), columns)
        return Text(inline(item))

    def _table(self, rows: list[list[Any]], columns: list[str], title: str | None = None, caption: str | None = None) -> RenderableType:
        """A Rich table of ``rows`` under ``columns``: a boxed grid, the header in bold, numeric columns on the right.

        ``caption`` is a row of the table itself, above the header and ruled
        off from it: a heading across the whole width of the table rather than
        a line above its box, and not a cell of its first column.
        """
        from rich.text import Text

        count = max([len(columns), *(len(row) for row in rows)])
        if count == 0 and caption is None:
            return Text("")
        if caption is None:
            return self._grid(rows, columns, count, title=title)
        return _captioned(self.console, self._grid, rows, columns, count, title, caption, unicode=self._unicode)

    def _grid(
        self,
        rows: list[list[Any]],
        columns: list[str],
        count: int,
        *,
        title: str | None = None,
        width: int | None = None,
    ) -> RenderableType:
        """``rows`` under ``columns`` as a boxed grid, ``count`` columns wide, every numeric column on the right."""
        from rich import box
        from rich.table import Table as RichTable
        from rich.text import Text

        body = [[inline(value) for value in row] + [""] * (count - len(row)) for row in rows]
        numeric = [bool(body) and all(_is_number(row[i]) for row in body) for i in range(count)]
        table = RichTable(
            title=title,
            title_style="bold",
            title_justify="left",
            box=box.SQUARE if self._unicode else box.ASCII,
            header_style="bold",
            show_header=bool(columns),
            width=width,
        )
        for index in range(max(count, 1)):
            name = columns[index] if index < len(columns) else ""
            table.add_column(Text(name), justify="right" if index < count and numeric[index] else "left")
        for row in body:
            table.add_row(*[Text(cell) for cell in row])
        return table

    def _branch(self, node: RichTree, label: str | None, value: Any) -> None:
        """Give ``node`` its label and its children: ``label: text`` for a scalar, ``label:`` over the children of anything else."""
        from rich.text import Text

        text = scalar(value)
        if text is not None:
            node.label = Text(f"{label}: {text}" if label is not None else text)
            return
        if label is not None:
            node.label = Text(f"{label}:")
        for child_label, item in _entries(value):
            self._branch(node.add(Text("")), child_label, item)
