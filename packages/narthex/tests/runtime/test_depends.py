"""Dependencies: what a command is given, and what that thing is given itself.

A dependency takes the context and other dependencies, never inputs. The engine
resolves them depth-first, once per invocation, and unwinds the generators in
reverse order. Run with::

    pytest
"""

from __future__ import annotations

from collections.abc import Iterator  # noqa: TC003  # get_type_hints resolves reflected dependency return annotations
from contextlib import suppress
from typing import TYPE_CHECKING, Any

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, parsers, scenarios

from narthex import App, AppContext, Depends, Field, NarthexError, UsageError

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support import Run

scenarios("runtime/dependencies.feature")


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


class TestNested:
    def test_the_inner_one_resolves_first_and_unwinds_last(self, run: Run) -> None:
        log: list[str] = []

        def inner(ctx: Ctx) -> Iterator[str]:
            log.append("inner before")
            try:
                yield "inner"
            finally:
                log.append("inner after")

        def outer(ctx: Ctx, dep: str = Depends(inner)) -> Iterator[str]:
            log.append("outer before")
            try:
                yield dep + "+outer"
            finally:
                log.append("outer after")

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(outer)) -> str:
            log.append("handler")
            return value

        assert run(app, "go") == (0, ["inner+outer"], "inner+outer\n", "")
        assert log == ["inner before", "outer before", "handler", "outer after", "inner after"]

    def test_a_failure_is_thrown_into_both_from_the_outside_in(self, run: Run) -> None:
        log: list[str] = []

        def inner(ctx: Ctx) -> Iterator[str]:
            try:
                yield "inner"
            except BaseException as exc:
                log.append(f"inner saw {type(exc).__name__}")
                raise

        def outer(ctx: Ctx, dep: str = Depends(inner)) -> Iterator[str]:
            try:
                yield dep
            except BaseException as exc:
                log.append(f"outer saw {type(exc).__name__}")
                raise

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(outer)) -> None:
            raise NarthexError("boom")

        code, records, out, err = run(app, "go")
        assert (code, records, out) == (1, [], "")
        assert "error: boom" in err
        assert log == ["outer saw NarthexError", "inner saw NarthexError"]

    def test_a_dependency_cannot_swallow_the_failure(self, run: Run) -> None:
        def inner() -> Iterator[str]:
            with suppress(BaseException):
                yield "inner"

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(inner)) -> None:
            raise NarthexError("boom")

        code, _, _, err = run(app, "go")
        assert code == 1
        assert "error: boom" in err

    def test_the_same_dependency_is_resolved_once(self, run: Run) -> None:
        made: list[str] = []

        def inner() -> str:
            made.append("x")
            return "inner"

        def outer(dep: str = Depends(inner)) -> str:
            return dep + "+outer"

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(outer), again: str = Depends(inner)) -> str:
            return f"{value} {again}"

        assert run(app, "go")[1] == ["inner+outer inner"]
        assert made == ["x"]

    def test_use_cache_false_asks_for_a_fresh_one(self, run: Run) -> None:
        made: list[str] = []

        def inner() -> str:
            made.append("x")
            return "inner"

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(again: str = Depends(inner), fresh: str = Depends(inner, use_cache=False)) -> str:
            return f"{again} {fresh}"

        assert run(app, "go")[1] == ["inner inner"]
        assert made == ["x", "x"]

    def test_an_override_applies_inside_another_dependency(self, run: Run) -> None:
        def inner() -> str:
            return "inner"

        def outer(dep: str = Depends(inner)) -> str:
            return dep + "+outer"

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(outer)) -> str:
            return value

        app.dependency_overrides[inner] = lambda: "fake"
        assert run(app, "go")[1] == ["fake+outer"]


class NeedsContext:
    """A service whose ``__init__`` takes the context."""

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx


def get_dep() -> str:
    """What ``NeedsDependency`` is given by default."""
    return "inner"


class NeedsDependency:
    """A service whose ``__init__`` takes another dependency."""

    def __init__(self, dep: str = Depends(get_dep)) -> None:
        self.dep = dep


class Service:
    """A service with no inputs: one instance per invocation, faked by class."""

    ...


class TestClasses:
    """A class as a dependency: constructed once per invocation from its ``__init__``."""

    def test_it_is_constructed_with_the_context(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(service: NeedsContext = Depends(NeedsContext)) -> str:
            return "from the context" if isinstance(service.ctx, Ctx) else "not the context"

        assert run(app, "go") == (0, ["from the context"], "from the context\n", "")

    def test_it_takes_other_dependencies(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(service: NeedsDependency = Depends(NeedsDependency)) -> str:
            return service.dep

        assert run(app, "go")[1] == ["inner"]

    def test_one_class_is_one_instance_per_invocation(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(first: Service = Depends(Service), second: Service = Depends(Service)) -> str:
            return "one" if first is second else "two"

        assert run(app, "go")[1] == ["one"]

    def test_use_cache_false_asks_for_a_fresh_one(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(first: Service = Depends(Service), fresh: Service = Depends(Service, use_cache=False)) -> str:
            return "one" if first is fresh else "two"

        assert run(app, "go")[1] == ["two"]

    def test_it_can_be_replaced_for_a_test(self, run: Run) -> None:
        fake = Service()
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(service: Service = Depends(Service)) -> str:
            return "fake" if service is fake else "real"

        app.dependency_overrides[Service] = lambda: fake
        assert run(app, "go")[1] == ["fake"]


class TestDefaults:
    """The initial value of an input that was not given: its factory is resolved as a dependency is."""

    def test_a_factory_may_take_the_context(self, run: Run) -> None:
        def who(ctx: Ctx) -> str:
            return ctx.env.get("USER", "nobody")

        app = App("probe", ctx=Ctx)

        @app.cmd
        def greet(*, name: str = Field(default_factory=who, help="Who to greet")) -> str:
            return f"Hello, {name}!"

        assert run(app, "greet", env={"USER": "Ada"}) == (0, ["Hello, Ada!"], "Hello, Ada!\n", "")
        assert run(app, "greet", "--name", "Grace")[1] == ["Hello, Grace!"]
        assert run(app, "greet")[1] == ["Hello, nobody!"]

    def test_a_factory_may_be_replaced_for_a_test(self, run: Run) -> None:
        def who(ctx: Ctx) -> str:
            return "nobody"

        app = App("probe", ctx=Ctx)

        @app.cmd
        def greet(*, name: str = Field(default_factory=who, help="Who to greet")) -> str:
            return f"Hello, {name}!"

        app.dependency_overrides[who] = lambda: "Ada"
        assert run(app, "greet")[1] == ["Hello, Ada!"]

    def test_every_input_gets_a_value_of_its_own(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(
            *,
            first: list[str] = Field(default_factory=list, help="The first list"),
            second: list[str] = Field(default_factory=list, help="The second list"),
        ) -> list[list[str]]:
            first.append("changed")
            return [first, second]

        assert run(app, "go")[1] == [[["changed"], []]]

    def test_a_factory_that_fails_is_a_usage_error(self, run: Run) -> None:
        def refuse(ctx: Ctx) -> str:
            raise UsageError("no default here", hint="pass --name")

        app = App("probe", ctx=Ctx)

        @app.cmd
        def greet(*, name: str = Field(default_factory=refuse, help="Who to greet")) -> str:
            return f"Hello, {name}!"

        code, _, _, err = run(app, "greet")
        assert code == 2
        assert "no default here" in err
        assert "pass --name" in err


def link(name: str, inner: Callable[..., Any] | None, log: list[str]) -> Callable[..., Any]:
    """The dependency called ``name``: the innermost one when ``inner`` is ``None``, else one that needs ``inner``."""
    if inner is None:

        def innermost() -> Iterator[str]:
            log.append(f"{name} before")
            try:
                yield name
            finally:
                log.append(f"{name} after")

        return innermost

    def outer(value: str = Depends(inner)) -> Iterator[str]:
        log.append(f"{name} before")
        try:
            yield f"{value}+{name}"
        finally:
            log.append(f"{name} after")

    return outer


class TestProperties:
    """What holds of a chain of dependencies of any length."""

    # ``run`` keeps nothing between examples: it makes new streams for every line.
    @hypothesis.settings(suppress_health_check=[hypothesis.HealthCheck.function_scoped_fixture])
    @hypothesis.given(names=st.lists(st.text(alphabet="abcdef", min_size=1, max_size=3), unique=True, min_size=1, max_size=6))
    def test_a_chain_resolves_inwards_and_unwinds_outwards(self, run: Run, names: list[str]) -> None:
        log: list[str] = []
        chain = link(names[-1], None, log)
        for name in reversed(names[:-1]):
            chain = link(name, chain, log)
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(chain)) -> str:
            log.append("handler")
            return value

        text = "+".join(reversed(names))
        assert run(app, "go") == (0, [text], text + "\n", "")
        assert log == [f"{name} before" for name in reversed(names)] + ["handler"] + [f"{name} after" for name in names]


@pytest.fixture
def log() -> list[str]:
    """What the dependencies and the handler of the scenario did, in order."""
    return []


@pytest.fixture
def dependencies() -> dict[str, Callable[..., Any]]:
    """The dependencies of the app a scenario declared, by the name it gave them."""
    return {}


@given(parsers.parse('a command that depends on "{outer}", which depends on "{inner}"'), target_fixture="app")
def a_command_that_depends_on_two(log: list[str], dependencies: dict[str, Callable[..., Any]], outer: str, inner: str) -> App[Any]:
    inner_dep = link(inner, None, log)
    outer_dep = link(outer, inner_dep, log)
    dependencies[inner] = inner_dep
    dependencies[outer] = outer_dep
    app = App("probe", ctx=Ctx)

    @app.cmd
    def go(value: str = Depends(outer_dep)) -> str:
        log.append("handler")
        return value

    return app


@given(parsers.parse('a command that depends on "{inner}" twice'), target_fixture="app")
def a_command_that_depends_on_one_twice(log: list[str], dependencies: dict[str, Callable[..., Any]], inner: str) -> App[Any]:
    inner_dep = link(inner, None, log)
    dependencies[inner] = inner_dep
    app = App("probe", ctx=Ctx)

    @app.cmd
    def go(first: str = Depends(inner_dep), second: str = Depends(inner_dep)) -> str:
        log.append("handler")
        return f"{first} {second}"

    return app


@given(parsers.parse('"{name}" is overridden with "{value}"'))
def it_is_overridden(app: App[Any], dependencies: dict[str, Callable[..., Any]], name: str, value: str) -> None:
    app.dependency_overrides[dependencies[name]] = lambda: value
