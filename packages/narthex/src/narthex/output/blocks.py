"""The output blocks a renderer function can expose to its template: panels, columns, padding, alignment, Markdown and code.

``Blocks`` is mixed into an output that draws them on its console:
``RichOutput`` does, and so does any other output that
lays its text out itself, so a template is written once and rendered by the
output of the app. Each block returns text, and nothing is written for nothing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..core.errors import NarthexError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from rich.console import RenderableType


class Blocks:
    """The six blocks a renderer function's template can use, drawn by the output that mixes this in.

    The two things a block needs of its output, ``_unicode`` and ``_capture``, are
    declared here as the shape of ``self``; a subclass such as
    ``RichOutput`` fills them in. Declaring them keeps the
    mixin a complete type of its own, which is what the checker reads.
    """

    if TYPE_CHECKING:

        @property
        def _unicode(self) -> bool:
            """True when box-drawing characters may be written."""
            ...

        #: What the console writes for a renderable, without the newline that would end it.
        _capture: Callable[..., str]

    def panel(self, text: str, *, title: str | None = None) -> str:
        """``text`` in a box across the terminal, with an optional title on its top edge."""
        from rich import box
        from rich.panel import Panel
        from rich.text import Text

        if not text:
            return ""
        return self._capture(
            Panel(
                Text(text),
                title=Text(title, style="bold") if title is not None else None,
                title_align="left",
                box=box.SQUARE if self._unicode else box.ASCII,
            ),
            trim=True,
        )

    def columns(self, items: Sequence[str]) -> str:
        """Several texts side by side, as many to a line as the terminal takes."""
        from rich.columns import Columns
        from rich.text import Text

        if not items:
            return ""
        return self._capture(Columns([Text(item) for item in items]), trim=True)

    def padding(self, text: str, *, size: int = 1) -> str:
        """``text`` with ``size`` blank columns on either side and ``size`` blank lines above and below."""
        from rich.padding import Padding
        from rich.text import Text

        if not text:
            return ""
        return self._capture(Padding(Text(text), max(0, size)), trim=True)

    def align(self, text: str, *, where: str = "left", width: int | None = None) -> str:
        """``text`` aligned ``where`` (``left``, ``center`` or ``right``) in a field of ``width`` columns, the terminal's by default."""
        from rich.align import Align
        from rich.constrain import Constrain
        from rich.text import Text

        if where not in ("left", "center", "right"):
            raise NarthexError(f"align: {where!r} is not left, center or right")
        if not text:
            return ""
        drawn: RenderableType = Text(text)
        if where != "left":
            drawn = Align(Text(text), align="center" if where == "center" else "right")
        return self._capture(drawn if width is None else Constrain(drawn, max(1, width)), trim=True)

    def markdown(self, text: str) -> str:
        """Markdown source as laid-out text: headings, lists, emphasis, quotes, rules and code blocks."""
        from rich.markdown import Markdown

        if not text:
            return ""
        drawn = self._capture(Markdown(text), trim=True)
        if not self._unicode:
            # The bullet and the quote bar are the only marks of Rich's own that Markdown writes.
            drawn = drawn.replace("\u2022", "*").replace("\u258c", "|")
        return drawn

    def syntax(self, code: str, *, lexer: str = "text", line_numbers: bool = False) -> str:
        """Source code as text, highlighted when the terminal takes colour; ``lexer`` is the name of a Pygments lexer."""
        from rich.syntax import Syntax

        if not code:
            return ""
        drawn = Syntax(code.removesuffix("\n"), lexer, line_numbers=line_numbers, word_wrap=True)
        if drawn.lexer is None:
            raise NarthexError(
                f"syntax: there is no lexer named {lexer!r}",
                hint="a lexer is a Pygments name such as python, json or bash",
            )
        return self._capture(drawn, trim=True)
