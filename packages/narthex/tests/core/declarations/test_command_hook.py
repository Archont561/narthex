"""What a hook may ask for: what is checked when an app starts."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from narthex import App, AppContext, Outcome

if TYPE_CHECKING:
    from tests.support import Run


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


class TestDeclarations:
    def test_a_hook_that_asks_for_an_input_is_a_startup_error(self, run: Run) -> None:
        app = App("root", ctx=Ctx)

        @app.before
        def bad(name: str) -> None:
            return None

        @app.cmd
        def go() -> str:
            return "ok"

        code, records, out, err = run(app, "go")
        assert (code, records, out) == (1, [], "")
        assert "before hook bad: parameter 'name' has no default" in err

    def test_a_before_hook_cannot_ask_for_the_outcome(self, run: Run) -> None:
        app = App("root", ctx=Ctx)

        @app.before
        def early(outcome: Outcome) -> None:
            return None

        @app.cmd
        def go() -> str:
            return "ok"

        code, _, _, err = run(app, "go")
        assert code == 1
        assert "before hook early: 'outcome' asks for the outcome" in err
