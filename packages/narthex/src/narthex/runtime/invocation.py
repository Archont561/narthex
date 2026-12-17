"""The invocation: one run of one command, and what it produced.

``Invocation`` is everything one run is — where it runs, what it was asked, what it
has written — and nothing that drives it: the pipeline that creates one and runs it is
``narthex.runtime.engine``. ``Result`` is what the pipeline hands back: an exit
code, the records, and the error or the help text when there is one.

Nothing here prints a failure. A ``Result`` carries the error, and the caller decides
how to report it: the CLI writes it to the host's stderr, an MCP server turns it into a
tool error.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..core.codecs import codec
from ..core.declarations.field import UNSET
from ..core.errors import NarthexError, OutputError, check_text
from ..core.origin import Origin
from ..core.reflect import base, item_type
from ..core.vocabulary import humanize
from ..output.shapes import candidates
from ..output.template import TemplateRenderer
from ..output.tsv import records
from .context import AppContext, Plan
from .models import Options, PromptKind, PromptSpec

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.declarations.command import Command, Input
    from ..core.declarations.renderer import Renderer
    from ..core.tree import Node
    from ..output.ports import Output
    from .ports import Host


def json_line(value: Any) -> str:
    """One record as one compact JSON document."""
    try:
        data = codec.json_of(value)
    except RecursionError:
        raise OutputError("cannot encode a value that contains itself") from None
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def template_dirs(node: Node) -> list[Path]:
    """The template directories of the apps ``node`` is under: the nearest app's first, then the ones further out."""
    directories: list[Path] = []
    for group in reversed(node.chain):
        directories.extend(getattr(group, "templates", ()))
    return directories


def prompt_spec(param: Input) -> PromptSpec:
    """The question to ask when a required input is missing: the widget follows the type."""
    kind: PromptKind
    if param.secret:
        kind = "password"
    elif param.negatable:
        kind = "confirm"
    elif param.repeatable and param.choices:
        kind = "checkbox"
    elif param.repeatable:
        kind = "lines"
    elif param.choices:
        kind = "select"
    else:
        kind = "text"
    return PromptSpec(
        label=param.prompt or param.help or humanize(param.name),
        kind=kind,
        what=param.what,
        choices=param.choices,
        default=UNSET if param.required else param.default,
        type=item_type(param.type) if param.repeatable else base(param.type),
        secret=param.secret,
        convert=param.convert,
        validate=param.validate,
    )


@dataclass
class Invocation:
    """Everything one invocation is: where it runs, what it was asked, and what it has written."""

    root: App[Any]
    node: Node
    command: Command
    options: Options
    host: Host
    env: Mapping[str, str]
    cwd: Path
    argv: tuple[str, ...]
    ctx: AppContext[Any]
    plan: Plan
    #: What lays out the text of this invocation: the app's output, bound to the host.
    output: Output
    #: The templates a renderer of this invocation is rendered with: the directories of the apps it runs under.
    templates: TemplateRenderer = field(default_factory=TemplateRenderer)
    records: list[Any] = field(default_factory=list[Any])
    #: Where each input's value came from, in declaration order, with no value in it.
    origins: list[Origin] = field(default_factory=list[Origin])
    settings: Any = None
    dry_depth: int = 0

    @property
    def dry(self) -> bool:
        """True under ``--dry-run``: the command declares its steps instead of running them."""
        return self.options.dry_run

    def emit(self, value: Any, *, columns: Sequence[str] | None = None, shape: Any = None) -> None:
        """Record ``value`` and write it: rendered for a human, or one JSON line under ``--json``."""
        self.records.append(value)
        out = self.host.stdout
        if out is None:
            return
        if self.options.json:
            out.write(json_line(value) + "\n")
        else:
            text = self.render_text(value, columns=columns, shape=shape)
            if text:
                out.write(text if text.endswith("\n") else text + "\n")
        self.host.flush()

    def emit_plan(self) -> None:
        """Write the plan of a dry run through the output channel."""
        record = {"dry_run": True, "steps": list(self.plan.steps)}
        self.records.append(record)
        out = self.host.stdout
        if out is None:
            return
        if self.options.json:
            out.write(json_line(record) + "\n")
        else:
            for step in self.plan.steps:
                out.write(f"would {step}\n")
        self.host.flush()

    def _draws(self) -> bool:
        """True when the value should be drawn for a person rather than written as text for a program.

        A shape's own renderer is its author's decision and always wins (see
        ``render_text``). What this decides is the *built-in* view: a
        terminal gets the table, and a pipe gets a tab-separated line, because
        ``demo rows | cut -f2`` is the way a CLI is normally used and a box
        drawn for a human gives ``|----+|`` to ``cut``. ``--table`` asks for the
        table anyway, and ``--json`` is answered before this is ever asked.
        """
        return self.options.table or self.host.tty

    def render_text(self, value: Any, *, columns: Sequence[str] | None = None, shape: Any = None) -> str:
        """The text of one value: its shape renderer if one is registered, else the built-in view."""
        renderer, per_item = self.find_renderer(value, shape)
        if renderer is not None and not per_item:
            return self._call_renderer(renderer, value)
        if renderer is not None:
            return "\n".join(self._render_item(item, columns) for item in value)
        if not self._draws():
            written = records(value, columns=columns)
            if written is not None:
                return written
        return self.output.view(value, columns=columns)

    def _render_item(self, item: Any, columns: Sequence[str] | None) -> str:
        """One item of a list whose renderer is registered for the item type, not for the list."""
        renderer, per_item = self.find_renderer(item)
        if renderer is not None and not per_item:
            return self._call_renderer(renderer, item)
        if not self._draws():
            written = records(item, columns=columns)
            if written is not None:
                return written
        return self.output.view(item, columns=columns)

    def find_renderer(self, value: Any, shape: Any = None) -> tuple[Renderer | None, bool]:
        """The renderer for ``value``: the nearest app in the chain that registered one, and whether it is per item."""
        chain = tuple(reversed(self.node.chain))
        for key, per_item in candidates(value, shape):
            for app in chain:
                renderer = app.renderer_for(key)
                if renderer is not None:
                    return renderer, per_item
        return None, False

    def _call_renderer(self, renderer: Renderer, value: Any) -> str:
        """The text one registered renderer function returns for ``value``."""
        fn = renderer.fn
        return check_text(fn(self.ctx, value), source=getattr(fn, "__name__", repr(fn)))


@dataclass
class Result:
    """What one invocation produced: its exit code, its records, and the error or help text when there is one.

    ``node`` is where the command line pointed, which a help answer needs in
    order to name itself; ``help_asked`` is true when a help flag asked for the
    help rather than a group having no command to run.
    """

    exit_code: int
    records: list[Any]
    options: Options = field(default_factory=Options)
    error: BaseException | None = None
    ctx: Any = None
    help: str | None = None
    """The help text, once it has been rendered; ``None`` when the help was not asked for."""
    help_of: Callable[[], str] | None = None
    """How to render the help text; kept instead of the text so that ``--json`` never needs a template."""
    node: Node | None = None
    help_asked: bool = False

    def help_text(self) -> str | None:
        """The help text, rendered now if it has not been already."""
        if self.help is None and self.help_of is not None:
            self.help = self.help_of()
        return self.help


def new_invocation(
    root: App[Any],
    node: Node,
    *,
    options: Options,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    argv: Sequence[str] = (),
) -> Invocation:
    """An invocation of the node's command on a fresh context: what runs a command, and what a completion asks its app.

    The context is bound but nothing has run: no settings are loaded, no hook
    has been called. ``argv`` is the command line as it was typed.
    """
    command = node.command
    if command is None:
        raise NarthexError(f"{' '.join(node.path)} is not a command")
    ctx = root.new_context()
    inv = Invocation(
        root=root,
        node=node,
        command=command,
        options=options,
        host=host,
        env=env,
        cwd=cwd,
        argv=tuple(argv),
        ctx=ctx,
        plan=Plan(ctx),
        output=root.output.for_terminal(host),
        templates=TemplateRenderer(template_dirs(node)),
    )
    ctx._bind(inv)
    return inv
