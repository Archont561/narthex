"""What a dependency may ask for: what is checked when an app starts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from narthex import App, AppContext, Depends

if TYPE_CHECKING:
    from tests.support import Run


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


class TestDeclarations:
    def test_a_dependency_that_asks_for_an_input_is_a_startup_error(self, run: Run) -> None:
        def needs_input(ctx: Ctx, month: str) -> str:
            return month

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(needs_input)) -> str:
            return value

        code, records, out, err = run(app, "go")
        assert (code, records, out) == (1, [], "")
        assert "probe go: dependency needs_input: parameter 'month' has no default" in err

    def test_a_nested_dependency_is_checked_too(self, run: Run) -> None:
        def needs_input(month: str) -> str:
            return month

        def outer(dep: str = Depends(needs_input)) -> str:
            return dep

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(outer)) -> str:
            return value

        code, _, _, err = run(app, "go")
        assert code == 1
        assert "dependency needs_input: parameter 'month' has no default" in err

    def test_a_dependency_cycle_is_a_startup_error(self, run: Run) -> None:
        # The defaults are set afterwards so that each can name the other.
        def a(dep: str) -> str:
            return dep

        def b(dep: str) -> str:
            return dep

        a.__defaults__ = (Depends(b),)
        b.__defaults__ = (Depends(a),)

        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(value: str = Depends(a)) -> str:
            return value

        code, records, out, err = run(app, "go")
        assert (code, records, out) == (1, [], "")
        assert "dependencies form a cycle: a -> b -> a" in err


class TestASignatureThatCannotBeRead:
    """A callable whose signature `inspect` refuses is refused by name, not crashed on.

    `Declaration.__init__` records the failure instead of raising, which makes the
    `signature is None` branch in `Dependency.problems` reachable. It is kept rather
    than deleted to satisfy a checker -- this test is what says so.
    """

    def test_a_dependency_with_no_readable_signature_says_why(self) -> None:
        import inspect
        from unittest import mock

        from narthex.core.declarations.command import Dependency

        with mock.patch.object(inspect, "signature", side_effect=ValueError("builtin has no signature")):
            dependency = Dependency(lambda: 1)
        assert dependency.signature is None
        assert dependency.signature_error == "builtin has no signature"
        (problem,) = dependency.problems()
        assert "cannot read its signature (builtin has no signature)" in problem.message

    def test_a_hook_with_no_readable_signature_says_why(self) -> None:
        import inspect
        from unittest import mock

        from narthex.core.declarations.command_hook import CommandHook

        with mock.patch.object(inspect, "signature", side_effect=ValueError("no signature")):
            hook = CommandHook(lambda ctx: None, when="before")
        (problem,) = hook.problems()
        assert "cannot read its signature (no signature)" in problem.message
