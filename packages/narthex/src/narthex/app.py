"""``App``: a command group that can be run.

``App("myapp", help=..., ctx=Ctx, settings=Settings(Model), agent=Agent())``
declares the root. It is a ``CommandGroup``, so it
declares commands, renderers, hooks and sub-groups like any other group, and it
adds what only the root has: the context class, the services (settings, agent,
shell), the dependency overrides and ``invoke`` / ``ainvoke`` / ``run`` /
``ir``.

The services are what the built-ins are made of. Each owns its command group —
``<app> config``, ``<app> agents``, ``<app> shell`` — and its dependency
provider, ``get_settings``, ``get_agent``, ``get_shell``. This module registers
the built-in group factories, keeping command modules above the service layer.
"""

from __future__ import annotations

import importlib.util
import inspect
import io
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Generic, NoReturn, TextIO, TypeVar, cast, get_origin

from .core import serialize
from .core.declarations.base import IR_VERSION
from .core.declarations.group import CommandGroup
from .core.errors import StartupError
from .core.problems import Problem
from .core.reflect import is_context
from .core.tree import Node, build
from .output.plain import PlainOutput
from .output.rich import RichOutput
from .runtime.context import AppContext
from .runtime.host import TerminalHost
from .runtime.native import cli as native_cli
from .runtime.native import drive as native_drive
from .shell import Shell

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from .agents.ports import AgentPort
    from .core.declarations.command_hook import CommandHook
    from .output.ports import Output
    from .settings import Settings
    from .shell.ports import ShellPort

if sys.version_info >= (3, 13):
    CtxT = TypeVar("CtxT", bound=AppContext[Any], default=AppContext[Any])
else:  # ``default=`` is 3.13; on 3.11 and 3.12 the backport is the same object, spelled the same way
    from typing_extensions import TypeVar as _TypeVar

    CtxT = _TypeVar("CtxT", bound=AppContext[Any], default=AppContext[Any])


def _tty(stream: TextIO | None, said: bool | None) -> bool:
    """Whether what this run writes is going to a person: what the caller said, else what the stream is.

    No stream at all is a caller holding buffers, and that caller is reading
    them; a stream that is there is asked (`isatty`), because a real pipe must
    get a pipe.
    """
    if said is not None:
        return said
    return stream is None or not _piped(stream)


def _piped(stream: TextIO) -> bool:
    """True when ``stream`` is a pipe or a file rather than a terminal: what the view turns on."""
    try:
        return not stream.isatty()
    except (AttributeError, ValueError):
        return False


def _default_output() -> Output:
    """Rich when it is installed, the plain layout when it is not.

    Rich is an extra (``pip install narthex[rich]``), not a requirement, so an app
    that was installed without it must still run. What it loses is decoration --
    colour, box-drawing, alignment -- not information.
    """
    try:
        available = importlib.util.find_spec("rich") is not None
    except (ImportError, ValueError):
        available = False  # absent, or a finder that refuses to say: either way, lay it out plainly
    return RichOutput() if available else PlainOutput()


class App(CommandGroup[CtxT], Generic[CtxT]):
    """The application: a command group plus a context class, settings, an agent surface and a way to run it.

    ``App("myapp", help=..., ctx=Ctx, settings=Settings(Model), agent=Agent())``
    declares the root; ``App("invoice", help=...)`` declares a sub-app, which
    is mounted with ``app.include(invoice)``. Everything a
    ``CommandGroup`` declares is declared the same way
    here: ``@app.cmd``, ``@app.renderer``, ``@app.before``, ``@app.after`` and
    ``app.include``.

    ``settings`` and ``agent`` are the services of those names, mounted as the
    ``config`` and ``agents`` groups when they are given; ``shell`` is the shell
    service, which every app has.

    ``templates`` are directories searched before the built-in templates of
    the framework, for the help, the completion scripts, the skill document,
    the templates renderer functions call with ``ctx.render_template(...)``,
    and the files ``narthex new`` writes: a file of the same name in one of
    them is rendered instead. The skill document override is
    ``agents/templates/Skill.md.j2``. A relative directory is relative to the
    working directory of the process.

    ``output`` is what lays out the text a human reads: ``RichOutput()`` from
    ``narthex.output.rich``, which draws every table, tree and style with Rich.
    Another implementation of the ``Output`` port is given here.

    ``help_template`` is the Jinja2 template the help is rendered with, for
    this app and for everything under it: ``output/help.txt.j2`` unless
    this app or one it is mounted in names another. It is looked up in the
    ``templates`` directories first, then among the built-in ones.
    """

    kind: ClassVar[str] = "app"

    def __init__(
        self,
        name: str,
        *,
        version: str = "",
        help: str = "",
        ctx: type[CtxT] | None = None,
        settings: Settings[Any] | None = None,
        agent: AgentPort | None = None,
        shell: ShellPort | None = None,
        mcp: bool | None = None,
        templates: str | Path | Iterable[str | Path] = (),
        output: Output | None = None,
        help_template: str | None = None,
    ) -> None:
        super().__init__(name, help=help, mcp=mcp)
        #: What ``--version`` prints: the app's own release, which the IR does not carry (§9.8: declarations, not runs).
        self.version = version
        self.ctx_type: type[CtxT] = ctx if ctx is not None else cast("type[CtxT]", AppContext[Any])
        self.settings = settings
        self.agent = agent
        self.shell: ShellPort = shell if shell is not None else Shell()
        #: What lays out the text a human reads; the engine binds it to the terminal of each invocation.
        self.output: Output = output if output is not None else _default_output()
        #: The template the help of this app and of everything under it is rendered with; ``None`` leaves it to the app it is mounted in.
        self.help_template: str | None = help_template
        #: Directories whose templates are rendered instead of the built-in ones of the same name.
        self.templates: tuple[Path, ...] = (Path(templates),) if isinstance(templates, (str, Path)) else tuple(Path(item) for item in templates)
        #: ``app.dependency_overrides[get_db] = fake_db`` replaces one dependency in tests.
        self.dependency_overrides: dict[Callable[..., Any], Callable[..., Any]] = {}
        #: The clock ``ctx.clock()`` reads; a test gives it one of its own with ``narthex.testing.run(clock=...)``.
        self.clock: Callable[[], datetime] = datetime.now
        self._built = False

    def _builtins(self) -> None:
        """Mount the groups of the services: ``config``, ``agents`` and ``shell``, which no agent may call. Runs once."""
        if self._built:
            return
        self._built = True
        if self.settings is not None:
            self._mount(self.settings.group(), name="config", builtin=True)
        if self.agent is not None:
            self._mount(self.agent.group(), name="agents", builtin=True)
        self._mount(self.shell.group(), name="shell", builtin=True)

    def problems(self) -> list[Problem]:
        """What is wrong with the app itself and with what is declared under it."""
        problems: list[Problem] = []
        declared: Any = self.ctx_type
        if is_context(declared):
            cls: Any = get_origin(declared) or declared
            try:
                parameters = list(inspect.signature(cls).parameters.values())
            except (TypeError, ValueError):
                parameters = []
            if any(p.default is inspect.Parameter.empty for p in parameters):
                problems.append(Problem(f"{cls.__name__} must be constructible without arguments"))
        else:
            problems.append(Problem(f"ctx must be an AppContext subclass, not {self.ctx_type!r}"))
        if self.settings is not None:
            problems.extend(self.settings.problems())
        return [*problems, *super().problems()]

    def tree(self) -> Node:
        """The command tree of the app: every declaration resolved, the built-in groups mounted.

        Every declaration problem is raised at once, as a
        ``StartupError``. The tree is built once and
        kept until something is declared.
        """
        if self._tree_cache is None:
            self._builtins()
            node = build(self)
            if self.agent is not None:
                problems = [Problem(message) for message in self.agent.problems(node)]
                if problems:
                    raise StartupError.of(problems)
            self._tree_cache = node
        return self._tree_cache

    def new_context(self) -> CtxT:
        """A new context of the app's class, unbound."""
        return self.ctx_type()

    def invoke(
        self,
        argv: Sequence[str],
        *,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        stdin: TextIO | None = None,
        env: Mapping[str, str] | None = None,
        cwd: str | Path | None = None,
        interactive: bool | None = None,
        tty: bool | None = None,
    ) -> tuple[int, list[Any]]:
        """Run one command line in-process and return ``(exit_code, records)``.

        With no streams nothing is written to the terminal: output, console lines
        and errors go to in-memory buffers, and ``tty`` defaults to true because a
        caller holding the buffers is reading them. A caller that gave a real pipe
        gets a pipe: then it is sniffed. ``interactive`` forces prompts on or off;
        by default they follow the streams.
        """
        return native_cli(
            self,
            list(argv),
            stdout=io.StringIO() if stdout is None else stdout,
            stderr=io.StringIO() if stderr is None else stderr,
            stdin=io.StringIO() if stdin is None else stdin,
            env=os.environ if env is None else env,
            cwd=Path.cwd() if cwd is None else Path(cwd),
            interactive=interactive,
            tty=_tty(stdout, tty),
        )

    async def ainvoke(
        self,
        argv: Sequence[str],
        *,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        stdin: TextIO | None = None,
        env: Mapping[str, str] | None = None,
        cwd: str | Path | None = None,
        interactive: bool | None = None,
        tty: bool | None = None,
    ) -> tuple[int, list[Any]]:
        """``invoke`` for an async caller: it runs on the caller's event loop."""
        environment = os.environ if env is None else env
        host = TerminalHost(
            stdin=io.StringIO() if stdin is None else stdin,
            stdout=io.StringIO() if stdout is None else stdout,
            stderr=io.StringIO() if stderr is None else stderr,
            env=environment,
            interactive=interactive,
            tty=_tty(stdout, tty),
        )
        return await native_drive(self, list(argv), host=host, env=environment, cwd=Path.cwd() if cwd is None else Path(cwd))

    def run(self, argv: Sequence[str] | None = None) -> NoReturn:
        """Run the CLI on the real streams and exit with its code."""
        code, _ = self.invoke(sys.argv[1:] if argv is None else argv, stdout=sys.stdout, stderr=sys.stderr, stdin=sys.stdin)
        try:
            sys.stdout.flush()
        except BrokenPipeError:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        raise SystemExit(code)

    def to_ir(
        self,
        *,
        base: Path | None = None,
        source: bool = False,
        inherited: tuple[tuple[CommandHook, ...], tuple[CommandHook, ...]] = ((), ()),
    ) -> dict[str, Any]:
        """The app as IR fields, its settings included."""
        descriptor = super().to_ir(base=base, source=source, inherited=inherited)
        descriptor["settings"] = self.settings.to_ir() if self.settings is not None else None
        return descriptor

    def ir(self, *, strict: bool = False) -> dict[str, Any]:
        """The whole app as JSON-serializable data: apps, commands, inputs, hooks, renderers, settings.

        What ``document`` writes for an app that builds. An app that does
        not build is a ``StartupError``, as it is
        when it is run.
        """
        self.tree()
        return serialize.with_defs({"ir": IR_VERSION, **self.to_ir()}, strict=strict)

    def document(self, *, base: Path | None = None, source: bool = False, strict: bool = False) -> dict[str, Any]:
        """The whole app as data, the way ``ir`` writes it, and never a failure.

        An app that does not build is described by its name and its
        ``problems``: the declaration problems the engine reports, the problems
        of its agent surface included. ``base`` makes file names relative to
        that directory; ``source`` adds the source of each function.
        """
        try:
            self.tree()
        except StartupError as exc:
            return serialize.unbuildable(self, exc.problems, base=base)
        return serialize.with_defs({"ir": IR_VERSION, **self.to_ir(base=base, source=source)}, strict=strict)


def _register_builtin_groups() -> None:
    """Register command factories without making services import their commands."""
    from .agents.commands import agents_group
    from .agents.service import register_group as register_agent_group
    from .settings.commands import config_group
    from .settings.service import register_group as register_settings_group
    from .shell.commands import shell_group
    from .shell.service import register_group as register_shell_group

    # The command modules import their service providers, so registration belongs
    # here rather than in a service module that would import its commands back.
    register_agent_group(agents_group)
    register_settings_group(config_group)
    register_shell_group(shell_group)


_register_builtin_groups()
