"""The Jinja2 templates a renderer function can use for a data shape.

A renderer function calls ``ctx.render_template("invoice.txt.j2", value=value)``
to render one of the app's templates. The template receives three built-in names:

===========  ==================================================================
``value``    the value the engine is writing
``ctx``      the context of the invocation, as a renderer function receives it
``out``      the output of the invocation, which lays out what it is asked for
``**context`` extra names passed to ``ctx.render_template``
===========  ==================================================================

``out`` is the ``Output`` of the app, bound to the
terminal of the invocation: ``out.view(value)``, ``out.table(columns, rows)``,
``out.table(columns, rows, caption=...)``, ``out.tree(value)``, ``out.rule(title)``,
``out.style(text, color=...)``,
``out.panel(text, title=...)``, ``out.columns(items)``, ``out.padding(text)``,
``out.align(text, where=...)``, ``out.markdown(text)`` and
``out.syntax(code, lexer=...)`` each return text laid out for that terminal. A
table's ``caption`` is one row across the table itself, above the header,
with no column divider through it; its ``title`` is a line above the box.
Nothing here loads Jinja2 until a template is rendered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..core.errors import NarthexError

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from jinja2 import Environment

    from .ports import Output


class TemplateRenderer:
    """The templates of one invocation: the directories searched before the built-in ones, and the environment that renders them.

    The environment is built when the first template is rendered, so an
    invocation that writes no template never loads Jinja2; it is kept, so a
    template that renders a list of values is compiled once.
    """

    def __init__(self, directories: Iterable[Path] = ()) -> None:
        self.directories = tuple(directories)
        self.environment: Environment | None = None
        """The environment the templates are rendered with; built when the first template is rendered, and kept after that."""

    def render(self, name: str, *, value: Any, ctx: Any, out: Output, **context: Any) -> str:
        """Render ``name`` with ``value``, ``ctx``, ``out`` and extra ``context``; return text without trailing newlines.

        A template that cannot be found or rendered is a
        ``NarthexError`` that names it.
        """
        from ..extras import require

        TemplateError, TemplateNotFound = require("jinja2").TemplateError, require("jinja2").TemplateNotFound
        if self.environment is None:
            from ..templating.environment import environment

            self.environment = environment(overrides=self.directories)
        try:
            text = self.environment.get_template(name).render(value=value, ctx=ctx, out=out, **context)
        except TemplateNotFound:
            raise NarthexError(
                f"the renderer template {name!r} was not found",
                hint="put it in a directory of App(..., templates=...), or name a built-in template",
            ) from None
        except TemplateError as exc:
            raise NarthexError(f"the renderer template {name!r}: {exc}") from None
        return text.rstrip("\n")
