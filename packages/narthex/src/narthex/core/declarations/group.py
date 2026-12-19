"""``CommandGroup``: a named set of commands, renderers, hooks and sub-groups.

An ``App`` is a group that can also be run. A group that
is only mounted declares the same things and is never run on its own: the
built-in ``config``, ``agents`` and ``shell`` groups are plain groups, and so is
any sub-app that needs no context class, settings or agent surface.

``@group.cmd("name")`` registers a command, ``@group.cmd("")`` makes the group
itself a command, ``@group.renderer(shape)`` registers a function for the text
view of one data shape, ``@group.before`` and ``@group.after`` register hooks
that run around every command under the group, and
``group.include(sub)`` mounts a sub-group.
Each decorator builds one shape and hands it to ``CommandGroup.declare``;
what a group declares is in ``group.declarations``, and the group answers for
all of it: ``problems()``, ``to_ir()``, ``lint()``.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Generic, ParamSpec, TypeVar, overload

from ..ports import Context
from ..problems import Problem
from ..reflect import is_context, is_plan
from ..vocabulary import kebab
from .base import Registrable, Shape
from .command import Command
from .command_hook import CommandHook
from .field import UNSET
from .renderer import Renderer

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from ..tree import Node

P = ParamSpec("P")
R = TypeVar("R")
T = TypeVar("T")
if sys.version_info >= (3, 13):
    CtxT = TypeVar("CtxT", bound=Context, default=Context)
else:  # ``default=`` is 3.13; on 3.11 and 3.12 the backport is the same object, spelled the same way
    from typing_extensions import TypeVar as _TypeVar

    CtxT = _TypeVar("CtxT", bound=Context, default=Context)


@dataclass(frozen=True)
class Mount:
    """One ``include``: the group, its mount name, and whether to splice it into its parent."""

    name: str
    group: CommandGroup[Any]
    builtin: bool = False
    flatten: bool = False


@dataclass
class Declarations:
    """What one group has declared, in the order it was declared."""

    commands: list[Command] = field(default_factory=list[Command])
    #: The command of the group itself, from ``@group.cmd("")``.
    own: Command | None = None
    hooks: list[CommandHook] = field(default_factory=list[CommandHook])
    renderers: list[Renderer] = field(default_factory=list[Renderer])
    mounts: list[Mount] = field(default_factory=list[Mount])
    #: What declaring the same thing twice made wrong.
    problems: list[Problem] = field(default_factory=list[Problem])


class CommandGroup(Shape, Generic[CtxT]):
    """A name, a help text, and what is declared under it.

    ``CommandGroup("invoice", help=...)`` is a sub-app; ``App`` is the same thing
    plus the parts that only the root has (see ``App``).
    ``mcp=False`` hides every command under the group from agents unless a
    command says ``mcp=True``; ``builtin=True`` marks a group the framework
    mounts under a reserved name, which no agent ever sees.
    """

    kind: ClassVar[str] = "group"

    def __init__(self, name: str, *, help: str = "", mcp: bool | None = None, builtin: bool = False) -> None:
        self.name = name
        self.help = help
        self.mcp = mcp
        self.builtin = builtin
        self.declarations = Declarations()
        self._tree_cache: Node | None = None

    is_ctx = staticmethod(is_context)
    is_plan = staticmethod(is_plan)

    def declare(self, thing: Registrable) -> None:
        """Declare one shape under this group: a command, a hook, a renderer."""
        thing.register(self)
        self._tree_cache = None

    @overload
    def cmd(self, fn: Callable[P, R], /) -> Callable[P, R]: ...

    @overload
    def cmd(self, name: str = "", *, mcp: bool | None = None) -> Callable[[Callable[P, R]], Callable[P, R]]: ...

    def cmd(self, name: Any = UNSET, *, mcp: bool | None = None) -> Any:
        """Register a command. The decorated function is returned unchanged.

        ``@group.cmd`` and ``@group.cmd()`` name the command after the function;
        ``@group.cmd("close")`` names it; ``@group.cmd("")`` makes the group
        itself a command. ``mcp=False`` hides it from agents, ``mcp=True``
        exposes a command under a hidden group.
        """
        if callable(name):
            return self._command(kebab(getattr(name, "__name__", "command")), name, mcp)

        def register(fn: Callable[..., Any]) -> Callable[..., Any]:
            return self._command(name if name is not UNSET else kebab(getattr(fn, "__name__", "command")), fn, mcp)

        return register

    def _command(self, name: str, fn: Callable[..., Any], mcp: bool | None) -> Callable[..., Any]:
        own = name == ""
        self.declare(
            Command(
                fn,
                name=self.name if own else name,
                mcp=mcp,
                builtin=self.builtin,
                is_ctx=self.is_ctx,
                is_plan=self.is_plan,
                own=own,
            )
        )
        return fn

    def renderer(self, shape: type[T]) -> Callable[[Callable[[CtxT, T], str]], Callable[[CtxT, T], str]]:
        """Register a function as the text view of one data shape; see ``Renderer``.

        The function takes ``(ctx, value)`` and returns text. It can render a
        template with ``ctx.render_template("invoice.txt.j2", value=value)``
        or build custom text itself.
        """

        def register(fn: Callable[[CtxT, Any], str]) -> Callable[[CtxT, Any], str]:
            self.declare(Renderer(shape, fn))
            return fn

        return register

    def renderer_for(self, key: Any) -> Renderer | None:
        """The renderer this group declared for ``key``; the nearest group wins, so the caller asks inside out."""
        for renderer in self.declarations.renderers:
            if renderer.key is not None and renderer.key == key:
                return renderer
        return None

    def before(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Register a hook that runs before every command of this group and of the groups under it.

        ``@group.before`` on ``def hook(ctx: Ctx) -> None``. The hook may be
        ``async def``. It runs after the settings are loaded and before any
        input is asked for, so raising in it refuses the command before a
        prompt. A hook of the root group runs before one of a sub-group.
        """
        self.declare(CommandHook(fn, when="before", is_ctx=self.is_ctx, is_plan=self.is_plan))
        return fn

    def after(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Register a hook that runs after every command of this group and of the groups under it.

        ``@group.after`` on ``def hook(ctx: Ctx, outcome: Outcome) -> None``. The
        hook may be ``async def``. It runs whether the command succeeded, failed
        or was refused by a before hook, and sees the records, the exit code and
        the error. After hooks run from the innermost group outwards.
        """
        self.declare(CommandHook(fn, when="after", is_ctx=self.is_ctx, is_plan=self.is_plan))
        return fn

    def include(self, group: CommandGroup[Any], *, name: str | None = None, flatten: bool = False) -> None:
        """Mount a sub-group under this one, as ``name`` or under its own name.

        The same group may be mounted more than once under different names. The
        hooks of this group run for the sub-group's commands too, around the
        sub-group's own.

        ``flatten=True`` splices the commands and child groups into this group:
        the mounted group's name and node do not appear in the command tree or
        IR. Only a plain, namespace-only ``CommandGroup`` can be flattened: it
        cannot declare its own command, hooks, renderers or an MCP visibility
        policy. The group help does not appear. A flattened command or child
        group that collides with a sibling fails at startup and names both declarations.
        ``name`` has no effect when ``flatten=True``.
        """
        self._mount(group, name=name or group.name, builtin=False, flatten=flatten)

    def _mount(self, group: CommandGroup[Any], *, name: str, builtin: bool, flatten: bool = False) -> None:
        self._tree_cache = None
        self.declarations.mounts.append(Mount(name, group, builtin, flatten))

    def problems(self) -> list[Problem]:
        """What is wrong with what is declared under this group.

        Every problem is located by its path in the group: a command's problems
        are at the command's name, a hook's and a renderer's at the group.
        """
        declared = self.declarations
        problems = list(declared.problems)
        for command in declared.commands:
            problems.extend(problem.at((command.name,)) for problem in command.problems())
        if declared.own is not None:
            problems.extend(declared.own.problems())
        for hook in declared.hooks:
            problems.extend(hook.problems())
        for renderer in declared.renderers:
            problems.extend(renderer.problems())
        return problems

    def to_ir(
        self,
        *,
        base: Path | None = None,
        source: bool = False,
        inherited: tuple[tuple[CommandHook, ...], tuple[CommandHook, ...]] = ((), ()),
    ) -> dict[str, Any]:
        """The group as IR fields: what it declares, and the sub-groups mounted under it.

        ``inherited`` is the ``(before, after)`` hooks of the groups this one is
        mounted under; they are listed with the group's own, in the order they run.
        """
        from ..flattening import CommandEntry, MountEntry, expand_flattened

        declared = self.declarations
        own_before = tuple(hook for hook in declared.hooks if hook.when == "before")
        own_after = tuple(hook for hook in declared.hooks if hook.when == "after")
        before = (*inherited[0], *own_before)
        after = (*own_after, *inherited[1])
        commands = [{"kind": "command", "name": command.name, "command": command.to_ir(base=base, source=source)} for command in declared.commands]
        apps: list[dict[str, Any]] = []

        for mount in declared.mounts:
            if mount.flatten:
                for entry in expand_flattened(mount.group, label=mount.name, source=None, seen=(id(self),)):
                    if isinstance(entry, CommandEntry):
                        commands.append({"kind": "command", "name": entry.command.name, "command": entry.command.to_ir(base=base, source=source)})
                    elif isinstance(entry, MountEntry):
                        apps.append({**entry.mount.group.to_ir(base=base, source=source, inherited=(before, after)), "name": entry.mount.name})
            else:
                apps.append({**mount.group.to_ir(base=base, source=source, inherited=(before, after)), "name": mount.name})

        return {
            "kind": self.kind,
            "name": self.name,
            "help": self.help,
            "mcp": self.mcp,
            "hooks": [hook.to_ir(base=base, source=source) for hook in (*before, *after)],
            "renderers": [renderer.to_ir(base=base, source=source) for renderer in declared.renderers],
            "command": declared.own.to_ir(base=base, source=source) if declared.own is not None else None,
            "commands": commands,
            "apps": apps,
            "problems": [],  # an app with problems is described by its problems, not by a tree
        }
