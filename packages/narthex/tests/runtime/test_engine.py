"""App hooks: what runs around every command of an app.

``Depends`` provides a value to one command. A hook provides nothing and applies
to every command of its app and of the sub-apps mounted under it. Run with::

    pytest
"""

from __future__ import annotations

import json
import shlex
from typing import Any

import hypothesis
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, AppContext, Depends, Field, NarthexError, Outcome, Refused
from tests.support import RECORD, Result, Run

scenarios("runtime/hooks.feature")


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


class TestOrder:
    def test_before_hooks_run_inwards_and_after_hooks_outwards(self, run: Run) -> None:
        log: list[str] = []
        root = App("root", ctx=Ctx)
        sub = App("sub", ctx=Ctx)

        @root.before
        def root_before(ctx: Ctx) -> None:
            log.append("before root")

        @root.after
        def root_after(ctx: Ctx, outcome: Outcome) -> None:
            log.append("after root")

        @sub.before
        def sub_before(ctx: Ctx) -> None:
            log.append("before sub")

        @sub.after
        def sub_after(outcome: Outcome) -> None:
            log.append("after sub")

        @sub.cmd
        def go() -> str:
            log.append("handler")
            return "ok"

        root.include(sub)
        assert run(root, "sub", "go") == (0, ["ok"], "ok\n", "")
        assert log == ["before root", "before sub", "handler", "after sub", "after root"]

    def test_the_hooks_of_an_app_cover_its_sub_apps(self, run: Run) -> None:
        seen: list[Outcome] = []
        root = App("root", ctx=Ctx)
        sub = App("sub", ctx=Ctx)

        @root.after
        def record(ctx: Ctx, outcome: Outcome) -> None:
            seen.append(outcome)

        @sub.cmd
        def go() -> str:
            return "ok"

        root.include(sub)
        run(root, "sub", "go")
        assert [outcome.records for outcome in seen] == [["ok"]]


class TestRefusal:
    def test_a_before_hook_refuses_before_anything_is_asked(self, run: Run) -> None:
        asked: list[str] = []
        app = App("root", ctx=Ctx)

        @app.before
        def gate(ctx: Ctx) -> None:
            raise Refused("not today", hint="try tomorrow")

        @app.cmd
        def go(name: str = Field(prompt="Name")) -> str:
            asked.append(name)
            return name

        code, records, out, err = run(app, "go", stdin="acme\n", interactive=True)
        assert (code, records, out, asked) == (3, [], "", [])
        assert "Name" not in err
        assert "error: not today" in err
        assert "hint: try tomorrow" in err

    def test_after_hooks_still_see_a_refusal(self, run: Run) -> None:
        seen: list[Outcome] = []
        app = App("root", ctx=Ctx)

        @app.before
        def gate(ctx: Ctx) -> None:
            raise Refused("not today")

        @app.after
        def record(ctx: Ctx, outcome: Outcome) -> None:
            seen.append(outcome)

        @app.cmd
        def go() -> str:
            return "ok"

        assert run(app, "go")[0] == 3
        assert (seen[0].exit_code, seen[0].records) == (3, [])
        assert isinstance(seen[0].error, Refused)


class TestOutcomes:
    def test_an_after_hook_sees_records_exit_code_and_error(self, run: Run) -> None:
        seen: list[Outcome] = []
        app = App("root", ctx=Ctx)

        @app.after
        def record(ctx: Ctx, outcome: Outcome) -> None:
            seen.append(outcome)

        @app.cmd
        def ok() -> str:
            return "fine"

        @app.cmd
        def bad() -> None:
            raise NarthexError("broken")

        assert run(app, "ok")[0] == 0
        assert run(app, "bad")[0] == 1
        good, broken = seen
        assert (good.exit_code, good.records, good.error) == (0, ["fine"], None)
        assert (broken.exit_code, broken.records) == (1, [])
        assert str(broken.error) == "broken"

    def test_checking_the_output_in_a_hook(self, run: Run) -> None:
        """What an after hook is for in a test: assert on what the command produced."""
        problems: list[str] = []
        app = App("root", ctx=Ctx)

        @app.after
        def check(ctx: Ctx, outcome: Outcome) -> None:
            if outcome.exit_code == 0 and not outcome.records:
                problems.append(f"{ctx.command} wrote nothing")

        @app.cmd
        def silent() -> None:
            return None

        @app.cmd
        def loud() -> str:
            return "x"

        run(app, "silent")
        run(app, "loud")
        assert problems == ["root silent wrote nothing"]

    def test_an_after_hook_that_fails_becomes_the_failure(self, run: Run) -> None:
        app = App("root", ctx=Ctx)

        @app.after
        def check(ctx: Ctx, outcome: Outcome) -> None:
            raise Refused("the output is not acceptable")

        @app.cmd
        def go() -> str:
            return "ok"

        code, records, out, err = run(app, "go")
        assert (code, records, out) == (3, ["ok"], "ok\n")
        assert "the output is not acceptable" in err

    def test_the_first_failure_wins(self, run: Run) -> None:
        """A command that failed keeps its error when an after hook fails too."""
        app = App("root", ctx=Ctx)

        @app.after
        def check(ctx: Ctx, outcome: Outcome) -> None:
            raise Refused("hook failed")

        @app.cmd
        def go() -> None:
            raise NarthexError("command failed")

        code, _, _, err = run(app, "go")
        assert code == 1
        assert "command failed" in err
        assert "hook failed" not in err


class TestForms:
    def test_hooks_may_be_async_and_take_only_what_they_need(self, run: Run) -> None:
        log: list[str] = []
        app = App("root", ctx=Ctx)

        @app.before
        async def no_arguments() -> None:
            log.append("before")

        @app.after
        async def only_outcome(outcome: Outcome) -> None:
            log.append(f"after {outcome.exit_code}")

        @app.cmd
        def go() -> str:
            return "ok"

        assert run(app, "go")[0] == 0
        assert log == ["before", "after 0"]

    def test_depends_still_serves_the_command(self, run: Run) -> None:
        log: list[str] = []
        app = App("root", ctx=Ctx)

        def get_thing() -> str:
            return "thing"

        @app.before
        def before(ctx: Ctx) -> None:
            log.append("before")

        @app.cmd
        def go(thing: str = Depends(get_thing)) -> str:
            log.append("handler")
            return thing

        assert run(app, "go") == (0, ["thing"], "thing\n", "")
        assert log == ["before", "handler"]


class TestProperties:
    """What holds of every record a command returns."""

    # ``run`` keeps nothing between examples: it makes new streams for every line.
    @hypothesis.settings(suppress_health_check=[hypothesis.HealthCheck.function_scoped_fixture])
    @hypothesis.given(value=RECORD)
    def test_a_record_is_written_as_one_json_line(self, run: Run, value: Any) -> None:
        app: App[Any] = App("probe")

        @app.cmd
        def show() -> Any:
            """Show."""
            return value

        code, records, out, err = run(app, "--json", "show")
        assert (code, records, err) == (0, [value], "")
        assert out.endswith("\n")
        assert out.count("\n") == 1
        assert json.loads(out) == value


@pytest.fixture
def log() -> list[str]:
    """What the hooks and the handler of the scenario did, in order."""
    return []


@pytest.fixture
def outcomes() -> list[Outcome]:
    """What the after hook of the scenario saw."""
    return []


@given('the app "root" has the sub-app "sub", and both have a before hook and an after hook', target_fixture="app")
def an_app_and_its_sub_app_with_hooks(log: list[str]) -> App[Any]:
    root = App("root", ctx=Ctx)
    sub = App("sub", ctx=Ctx)

    @root.before
    def root_before(ctx: Ctx) -> None:
        log.append("before root")

    @root.after
    def root_after(ctx: Ctx, outcome: Outcome) -> None:
        log.append("after root")

    @sub.before
    def sub_before(ctx: Ctx) -> None:
        log.append("before sub")

    @sub.after
    def sub_after(outcome: Outcome) -> None:
        log.append("after sub")

    @sub.cmd
    def go() -> str:
        log.append("handler")
        return "ok"

    root.include(sub)
    return root


@given(parsers.parse('the app "root" has a before hook that refuses with "{reason}"'), target_fixture="app")
def an_app_whose_before_hook_refuses(reason: str) -> App[Any]:
    app = App("root", ctx=Ctx)

    @app.before
    def gate(ctx: Ctx) -> None:
        raise Refused(reason, hint="try tomorrow")

    return app


@given('the command "go" asks for a Name')
def the_command_asks_for_a_name(app: App[Any]) -> None:
    @app.cmd
    def go(name: str = Field(prompt="Name")) -> str:
        return name


@given('the app "root" has an after hook that records the outcome', target_fixture="app")
def an_app_whose_after_hook_records(outcomes: list[Outcome]) -> App[Any]:
    app = App("root", ctx=Ctx)

    @app.after
    def record(ctx: Ctx, outcome: Outcome) -> None:
        outcomes.append(outcome)

    return app


@given(parsers.parse('the command "bad" fails with "{message}"'))
def the_command_fails(app: App[Any], message: str) -> None:
    @app.cmd
    def bad() -> None:
        raise NarthexError(message)


@given(parsers.parse('the app "root" has an after hook that refuses with "{reason}"'), target_fixture="app")
def an_app_whose_after_hook_refuses(reason: str) -> App[Any]:
    app = App("root", ctx=Ctx)

    @app.after
    def check(ctx: Ctx, outcome: Outcome) -> None:
        raise Refused(reason)

    @app.cmd
    def go() -> str:
        return "ok"

    return app


@when(parsers.parse('I run "{command}" on the terminal with "{answer}"'), target_fixture="result")
def i_run_on_the_terminal(run: Run, app: App[Any], command: str, answer: str) -> Result:
    return Result(*run(app, *shlex.split(command), stdin=answer + "\n", interactive=True))


@then("nothing was asked")
def nothing_was_asked(result: Result) -> None:
    assert "Name" not in result.err


@then(parsers.parse('the outcome had the exit code {code:d} and the error "{message}"'))
def the_outcome_had(outcomes: list[Outcome], code: int, message: str) -> None:
    assert len(outcomes) == 1
    assert (outcomes[0].exit_code, str(outcomes[0].error)) == (code, message)
