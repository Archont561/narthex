"""The protocols of the running app: what the core needs of an application, a plan or a context.

A port names what the framework needs of something, not what it is. Nothing here
imports the modules that implement the ports at run time, so any module can
import a port without creating a cycle. The protocols of what an app declares
are in ``narthex.core.declarations.base``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from contextlib import AbstractContextManager
    from pathlib import Path

    from narthex.settings import Settings


class Application(Protocol):
    """What the core needs of the root application: its name and its settings service."""

    name: str
    settings: Settings[Any] | None


class Plan(Protocol):
    """What ``ctx.dry_run()`` yields: the steps a command declares under it."""

    steps: list[str]

    def step(self, text: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """The decorator that declares ``text`` as one step of the plan."""
        ...


class Context(Protocol):
    """What the core needs of the application context: where it runs and what it may plan.

    A provider in the core asks for the context by annotating this protocol; the
    mark is what ``is_context`` reads, so that the
    core never imports the context class itself.
    """

    __narthex_context__: ClassVar[bool] = True

    @property
    def app(self) -> Application:
        """The root application."""
        ...

    @property
    def cwd(self) -> Path:
        """The working directory the invocation starts from."""
        ...

    @property
    def env(self) -> Mapping[str, str]:
        """The environment the invocation sees."""
        ...

    @property
    def overrides(self) -> Mapping[str, str]:
        """The ``--set key=value`` settings of this invocation."""
        ...

    def dry_run(self) -> AbstractContextManager[Plan]:
        """Open a plan block: what the command would do, step by step."""
        ...
