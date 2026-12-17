"""``PlainOutput``: the text a human reads, laid out with nothing but this package.

This is what an app gets when Rich is not installed -- or when it is installed
and the app says ``output=PlainOutput()`` anyway. Every method of the
``Output`` protocol is here; what is lost is
decoration, not information:

- a record is one ``field: value`` per line, aligned;
- a sequence is a line per item, or an aligned table when the items are uniform;
- a tree is indented with two spaces per level;
- a panel, a rule and padding are drawn in ASCII, not box-drawing characters;
- Markdown is printed as its source, and code is printed as it is: no
  highlighting, because highlighting is what a colour library is for.

``--json`` and MCP never ask an output for anything, so an app whose callers are
machines is unaffected either way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from .shapes import as_mapping, inline, scalar

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from .ports import Terminal


class PlainOutput:
    """The built-in view of a value, and the blocks a template asks for, laid out without a dependency."""

    def __init__(self, terminal: Terminal | None = None) -> None:
        self._terminal = terminal

    @property
    def terminal(self) -> Terminal:
        """The terminal this output is bound to; an unbound one cannot know its width."""
        if self._terminal is None:
            raise ValueError("this PlainOutput is bound to no terminal")
        return self._terminal

    @property
    def width(self) -> int:
        """The width text is laid out for."""
        return max(1, self.terminal.width)

    def for_terminal(self, terminal: Terminal) -> PlainOutput:
        """The output for one invocation on ``terminal``."""
        return PlainOutput(terminal)

    def view(self, value: Any, *, columns: Sequence[str] | None = None) -> str:
        """The built-in view of a value: a record as fields, a sequence as lines or a table, a scalar as it is."""
        if value is None:
            return ""
        text = scalar(value)
        if text is not None:
            return text
        mapping = as_mapping(value)
        if mapping is not None:
            return self._fields(mapping)
        if not isinstance(value, (list, tuple, set, frozenset)):
            return str(value)
        items: list[Any] = list(cast("Iterable[Any]", value))
        found = [as_mapping(item) for item in items]
        mappings: list[Mapping[str, Any]] = [row for row in found if row is not None]
        if mappings and len(mappings) == len(items) and len({tuple(row) for row in mappings}) == 1:
            keys: list[str] = list(mappings[0])
            return self.table(keys, [[row[key] for key in keys] for row in mappings])
        return "\n".join(self.view(item) for item in items)

    def _fields(self, mapping: Mapping[str, Any]) -> str:
        """A record as one ``name: value`` per line, the values aligned."""
        if not mapping:
            return ""
        width = max(len(str(name)) for name in mapping)
        return "\n".join(f"{str(name).ljust(width)}  {inline(item)}" for name, item in mapping.items())

    def table(
        self,
        columns: Sequence[str],
        rows: Sequence[Sequence[Any]],
        *,
        title: str | None = None,
        caption: str | None = None,
    ) -> str:
        """A table as text: its columns, its rows, a title above it and a caption below the header."""
        cells = [[inline(value) for value in row] for row in rows]
        widths = [len(str(column)) for column in columns]
        for row in cells:
            for index, value in enumerate(row):
                if index < len(widths):
                    widths[index] = max(widths[index], len(value))
        lines: list[str] = []
        if title:
            lines.append(title)
            lines.append("")
        header = "  ".join(str(column).ljust(widths[index]) for index, column in enumerate(columns)).rstrip()
        lines.append(header)
        lines.append("  ".join("-" * width for width in widths))
        if caption:
            lines.append(caption)
            lines.append("  ".join("-" * width for width in widths))
        for row in cells:
            lines.append("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)).rstrip())
        return "\n".join(lines)

    def tree(self, value: Any) -> str:
        """A nested mapping or sequence as an indented tree."""
        lines: list[str] = []

        def walk(item: Any, depth: int) -> None:
            mapping = as_mapping(item)
            if mapping is not None:
                for name, child in mapping.items():
                    nested = as_mapping(child) is not None or isinstance(child, (list, tuple, dict))
                    lines.append("  " * depth + str(name) + ("" if nested else f": {inline(child)}"))
                    if nested:
                        walk(child, depth + 1)
                return
            if isinstance(item, (list, tuple)):
                for child in cast("Sequence[Any]", item):
                    lines.append("  " * depth + inline(child))
            else:
                lines.append("  " * depth + inline(item))

        walk(value, 0)
        return "\n".join(lines)

    def help(self, text: str) -> str:
        """The help text as it is, ending with a newline."""
        return text if text.endswith("\n") else text + "\n"

    def rule(self, title: str = "") -> str:
        """A rule of dashes across the terminal, with an optional title at its start."""
        rule = "-" * self.width
        return f"{title} {rule[: max(0, self.width - len(title) - 1)]}" if title else rule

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
        """The text as it is: emphasis without colour is noise, so nothing is added."""
        return text

    def panel(self, text: str, *, title: str | None = None) -> str:
        """The text in a box of ASCII, with an optional title on its top edge."""
        inner = max([len(line) for line in text.splitlines()] + [len(title or ""), 1])
        top = f"+-{title or ''}{'-' * max(0, inner - len(title or '') + 1)}+"
        body = [f"| {line.ljust(inner)} |" for line in text.splitlines()]
        return "\n".join([top, *body, f"+-{'-' * inner}-+"])

    def columns(self, items: Sequence[str]) -> str:
        """Texts side by side, as many to a line as the terminal takes."""
        if not items:
            return ""
        width = max(len(item) for item in items) + 2
        per_line = max(1, self.width // width)
        lines = ["".join(item.ljust(width) for item in items[start : start + per_line]).rstrip() for start in range(0, len(items), per_line)]
        return "\n".join(lines)

    def padding(self, text: str, *, size: int = 1) -> str:
        """The text with ``size`` blank columns either side and ``size`` blank lines above and below."""
        blank = " " * size
        body = [f"{blank}{line}" for line in text.splitlines()]
        return "\n".join(["", *[""] * (size - 1), *body, *[""] * (size - 1), ""])

    def align(self, text: str, *, where: str = "left", width: int | None = None) -> str:
        """The text aligned in a field of ``width`` columns, the terminal's by default."""
        span = self.width if width is None else width
        lines: list[str] = []
        for line in text.splitlines():
            if where == "right":
                lines.append(line.rjust(span))
            elif where == "center":
                lines.append(line.center(span).rstrip())
            else:
                lines.append(line)
        return "\n".join(lines)

    def markdown(self, text: str) -> str:
        """Markdown as its source: laying it out is what a markup library is for."""
        return text

    def syntax(self, code: str, *, lexer: str = "text", line_numbers: bool = False) -> str:
        """Code as it is written; ``line_numbers`` numbers the lines."""
        if not line_numbers:
            return code
        return "\n".join(f"{number:4d}  {line}" for number, line in enumerate(code.splitlines(), start=1))
