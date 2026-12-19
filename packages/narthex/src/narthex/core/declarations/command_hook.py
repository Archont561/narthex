"""App hooks: what runs around every command of an app, whatever the command is.

A before hook runs after the settings are loaded and before any input is asked
for, so raising in it refuses the command before a prompt. An after hook runs
when the command has ended, whether it succeeded, failed or was refused, and
sees its outcome. Both may be ``async def``. Before hooks run from the root app
inwards, after hooks from the innermost app outwards.

``Depends`` is for a command: it provides a value to one handler. A hook
provides nothing and applies to every command of its app and of the sub-apps
mounted under it.
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import TYPE_CHECKING, Any, Literal, get_origin

from ..reflect import is_context, is_plan
from .base import Declaration

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..problems import Problem
    from .group import CommandGroup

HookKind = Literal["before", "after"]


@dataclasses.dataclass(frozen=True)
class Outcome:
    """How a command ended, as the after hooks see it."""

    exit_code: int
    records: list[Any]
    error: BaseException | None


def is_outcome(ann: Any) -> bool:
    """True for an annotation that asks for the outcome of the command."""
    origin = get_origin(ann)
    if origin is not None:
        ann = origin
    return isinstance(ann, type) and issubclass(ann, Outcome)


class CommandHook(Declaration):
    """One ``@group.before`` or ``@group.after`` function.

    A hook takes the context, and an after hook the outcome too; anything else
    is in ``problems()``. ``call`` passes what its signature asks for.
    """

    kind = "hook"

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        when: HookKind,
        is_ctx: Callable[[Any], bool] = is_context,
        is_plan: Callable[[Any], bool] = is_plan,
    ) -> None:
        super().__init__(fn)
        self.when = when
        self._is_ctx = is_ctx
        self._is_plan = is_plan

    def problems(self) -> list[Problem]:
        """What stops this hook from being declared."""
        if not callable(self.fn):
            return [self.problem(f"{self.when} hook {self.name} is not callable")]
        signature: inspect.Signature | None = self.signature
        if signature is None:
            return [self.problem(f"{self.when} hook {self.name}: cannot read its signature ({self.signature_error})")]
        hints = self.hints or {}
        takes = "the context, the plan and the outcome" if self.when == "after" else "the context or the plan"
        problems: list[Problem] = []
        for param in signature.parameters.values():
            ann = hints.get(param.name)
            if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                problems.append(self.problem(f"{self.when} hook {self.name}: *{param.name} and **{param.name} are not supported"))
            elif param.default is not inspect.Parameter.empty or self._is_ctx(ann) or self._is_plan(ann):
                continue
            elif is_outcome(ann):
                if self.when == "before":
                    problems.append(self.problem(f"before hook {self.name}: {param.name!r} asks for the outcome, which does not exist yet"))
                continue
            else:
                problems.append(
                    self.problem(
                        f"{self.when} hook {self.name}: parameter {param.name!r} has no default; a {self.when} hook takes {takes}, not inputs"
                    )
                )
        return problems

    def fields(self) -> dict[str, Any]:
        """The fields of this hook in IR JSON, beside the common ones."""
        return {"when": self.when}

    def register(self, group: CommandGroup[Any]) -> None:
        """Declare this hook under ``group``."""
        group.declarations.hooks.append(self)

    async def call(self, *, ctx: Any, plan: Any = None, outcome: Outcome | None = None) -> None:
        """Call the hook with the arguments its signature asks for; an async hook is awaited."""
        hints = self.hints or {}
        kwargs: dict[str, Any] = {}
        if self.signature is not None:
            for param in self.signature.parameters.values():
                ann = hints.get(param.name)
                if self._is_ctx(ann):
                    kwargs[param.name] = ctx
                elif self._is_plan(ann):
                    kwargs[param.name] = plan
                elif outcome is not None and is_outcome(ann):
                    kwargs[param.name] = outcome
        result = self.fn(**kwargs)
        if inspect.isawaitable(result):
            await result
