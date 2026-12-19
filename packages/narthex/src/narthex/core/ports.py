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
    """What the invocation's plan is: the steps a command declares, and the block that emits them.

    The mark is what ``is_plan`` reads, so that the core never imports the
    plan class. A handler, dependency or hook asks for it by annotation, the
    same way it asks for the context.
    """

    __narthex_plan__: ClassVar[bool] = True

    steps: list[str]

    def step(self, text: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run ``fn`` and return its result; in a dry run record ``text`` and return ``None``."""
        ...

    async def astep(self, text: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Await ``fn`` and return its result; in a dry run record ``text`` and return ``None``."""
        ...

    def __enter__(self) -> Plan:
        """Open the plan region; the outermost exit in a dry run emits the steps."""
        ...

    def __exit__(self, *exc: object) -> None:
        """Close the plan region; the outermost exit in a dry run emits the steps."""
        ...

    async def __aenter__(self) -> Plan:
        """Open the plan region from an ``async`` body."""
        ...

    async def __aexit__(self, *exc: object) -> None:
        """Close the plan region from an ``async`` body."""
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
