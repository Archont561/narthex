"""Dependency resolution: who provides the values a handler and its dependencies ask for.

Dependencies are resolved depth-first and cached once per invocation;
``use_cache=False`` asks for a fresh instance. A dependency is a function or a
class: a class is constructed from its ``__init__``, which takes the context
and other dependencies the same way. A generator dependency is unwound when
the command ends.
"""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any

from ..core.declarations.depends import Depends
from ..core.reflect import hints_of, is_context, is_plan

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping


def _name(fn: Callable[..., Any]) -> str:
    return getattr(fn, "__name__", repr(fn))


class Resolver:
    """Resolves the dependencies of one invocation and unwinds the generators when it ends."""

    def __init__(self, *, ctx: Any, plan: Any, overrides: Mapping[Any, Callable[..., Any]]) -> None:
        self._ctx = ctx
        self._plan = plan
        self._overrides = overrides
        self._cache: dict[Any, Any] = {}
        self._exits: list[tuple[str, Any, str]] = []

    async def resolve(self, dependency: Callable[..., Any], *, use_cache: bool = True) -> Any:
        """The value ``dependency`` provides: resolved once, or afresh when ``use_cache`` is false."""
        target = self._overrides.get(dependency, dependency)
        if use_cache and dependency in self._cache:
            return self._cache[dependency]
        kwargs = await self._arguments(target)
        name = _name(target)
        if inspect.isasyncgenfunction(target):
            agen = target(**kwargs)
            try:
                value = await agen.__anext__()
            except StopAsyncIteration:
                raise RuntimeError(f"dependency {name} did not yield") from None
            self._exits.append(("agen", agen, name))
        elif inspect.isgeneratorfunction(target):
            gen = target(**kwargs)
            try:
                value = next(gen)
            except StopIteration:
                raise RuntimeError(f"dependency {name} did not yield") from None
            self._exits.append(("gen", gen, name))
        elif inspect.iscoroutinefunction(target):
            value = await target(**kwargs)
        else:
            value = target(**kwargs)
        if use_cache:
            self._cache[dependency] = value
        return value

    async def _arguments(self, target: Callable[..., Any]) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        try:
            parameters = list(inspect.signature(target).parameters.values())
        except (TypeError, ValueError):
            return kwargs
        # A class declares its inputs on __init__; its body holds attributes, not parameters.
        hints = hints_of(target.__init__ if inspect.isclass(target) else target) or {}
        for param in parameters:
            if isinstance(param.default, Depends):
                kwargs[param.name] = await self.resolve(param.default.dependency, use_cache=param.default.use_cache)
            elif is_context(hints.get(param.name)):
                kwargs[param.name] = self._ctx
            elif is_plan(hints.get(param.name)):
                kwargs[param.name] = self._plan
        return kwargs

    async def aclose(self, error: BaseException | None) -> BaseException | None:
        """Unwind every generator in reverse order and return the error to raise.

        When the command failed, its exception is thrown into each generator at
        the ``yield``, so ``except`` and ``finally`` around it see the failure.
        A dependency cannot swallow it: if it returns normally, ``error`` stays.
        An exception raised while unwinding replaces the error.
        """
        for kind, gen, name in reversed(self._exits):
            try:
                if kind == "gen":
                    if error is not None:
                        gen.throw(error)
                    else:
                        next(gen)
                        raise RuntimeError(f"dependency {name} yielded more than once")
                else:
                    if error is not None:
                        await gen.athrow(error)
                    else:
                        await gen.__anext__()
                        raise RuntimeError(f"dependency {name} yielded more than once")
            except (StopIteration, StopAsyncIteration):
                pass
            except BaseException as exc:
                error = exc
        self._exits.clear()
        return error
