"""An input bound to an environment variable, and where its value came from.

``Option(env="MYAPP_TOKEN")`` names one variable. The value is taken from the
first of these that is present: the token, the variable, the default, and -- for
a required input with none of them -- a prompt. ``ctx.origin`` answers which,
in a record with no value in it, so a handler can say what it acted on without
having anything to leak.

Run from the project root::

    pytest
"""

from __future__ import annotations

import dataclasses
import json
from typing import Annotated, Any, cast

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, AppContext, Argument, Option, Origin, Secret
from narthex.core.origin import SOURCES
from narthex.testing import run
from tests.support import Result, Run

scenarios("core/env.feature")

CANARY = "CANARY-s3cr3t-7f2a"
"""A value that must not appear in anything the framework writes. Searched for, never printed."""
INPUT_FIELD = "token"


class Ctx(AppContext):
    """A context that takes no arguments."""


def deploy_app() -> App[Ctx]:
    """An app whose one command declares three inputs, each bound to the same variable."""
    app: App[Ctx] = App("demo", ctx=Ctx)

    @app.cmd
    def deploy(
        ctx: Ctx,
        target: str = Option("prod", help="Where to deploy"),
        note: str = Option("none", env="DEMO_NOTE", help="A note, in the clear"),
        token: Secret[str] = Option(Secret("built-in"), env="MYAPP_TOKEN", help="The API token"),
    ) -> dict[str, str]:
        """Say where each value came from."""
        return {origin.name: origin.source for origin in ctx.origins}

    return app


class TestEnvBinding:
    """A variable named by ``env=`` is read when the token is absent."""

    def test_the_variable_is_read_when_no_token_is_given(self) -> None:
        result = run(deploy_app(), "deploy", env={"MYAPP_TOKEN": CANARY})
        assert result.code == 0
        assert result.record[INPUT_FIELD] == "env"

    def test_the_value_is_converted_as_the_annotation_says(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def count(limit: int = Option(3, env="DEMO_LIMIT", help="How many")) -> int:
            """Return the limit."""
            return limit

        assert run(app, "count", env={"DEMO_LIMIT": "7"}).record == 7

    def test_a_value_the_annotation_cannot_convert_is_a_usage_error(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def count(limit: int = Option(3, env="DEMO_LIMIT", help="How many")) -> int:
            """Return the limit."""
            return limit

        result = run(app, "count", env={"DEMO_LIMIT": "seven"})
        assert result.code == 2
        assert "DEMO_LIMIT" in result.err

    def test_the_field_own_conversion_comes_first(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def shout(word: str = Option("x", env="DEMO_WORD", convert=str.upper, help="A word")) -> str:
            """Return the word."""
            return word

        assert run(app, "shout", env={"DEMO_WORD": "quiet"}).record == "QUIET"

    def test_a_variable_that_is_set_and_empty_is_unset(self) -> None:
        """``FOO= demo`` is how a shell says nothing: it falls through, as doc-18 §6 says (§11.5)."""
        result = run(deploy_app(), "deploy", env={"MYAPP_TOKEN": ""})
        assert result.code == 0
        assert result.record[INPUT_FIELD] == "default"
        assert run(deploy_app(), "deploy", env={"MYAPP_TOKEN": CANARY}).record[INPUT_FIELD] == "env"

    def test_an_argument_may_name_a_variable_too(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def close(ctx: Ctx, month: Annotated[str, Argument(env="DEMO_MONTH", prompt="Month")]) -> str:
            """Close a month."""
            return f"{month}:{ctx.origin('month').source}"

        result = run(app, "close", env={"DEMO_MONTH": "2026-01"})
        assert result.code == 0
        assert result.record == "2026-01:env"


class TestPrecedence:
    """token > environment > default; a prompt is what a required input falls back to."""

    def test_the_token_beats_the_environment_and_the_default(self) -> None:
        result = run(deploy_app(), "deploy", "--token", "given", env={"MYAPP_TOKEN": CANARY})
        assert result.record[INPUT_FIELD] == "token"

    def test_the_environment_beats_the_default(self) -> None:
        result = run(deploy_app(), "deploy", env={"MYAPP_TOKEN": CANARY})
        assert result.record[INPUT_FIELD] == "env"

    def test_the_default_is_what_is_left(self) -> None:
        result = run(deploy_app(), "deploy")
        assert result.record[INPUT_FIELD] == "default"

    def test_an_input_with_no_variable_is_unaffected(self) -> None:
        result = run(deploy_app(), "deploy", env={"MYAPP_TOKEN": CANARY})
        assert result.record["target"] == "default"

    def test_a_required_input_is_satisfied_by_the_variable_without_asking(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def need(ctx: Ctx, token: Secret[str] = Option(env="MYAPP_TOKEN", help="The token")) -> str:
            """Require a token."""
            return ctx.origin("token").source

        result = run(app, "need", env={"MYAPP_TOKEN": CANARY}, interactive=True)
        assert (result.code, result.record) == (0, "env")

    def test_a_required_input_with_no_variable_is_refused(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def need(token: Secret[str] = Option(env="MYAPP_TOKEN", help="The token")) -> str:
            """Require a token."""
            return token.expose()

        result = run(app, "need", env={})
        assert result.code == 2
        assert "--token" in result.err


class TestTheOrigin:
    """``Origin(name, source, secret)`` is a record with no value, reachable from a command."""

    def test_the_record_has_no_field_that_could_hold_a_value(self) -> None:
        names = [field.name for field in dataclasses.fields(Origin)]
        assert names == ["name", "source", "secret"]
        assert not any("value" in name for name in names)
        assert not any("token" in name or "raw" in name for name in names)

    def test_the_sources_are_the_four_and_they_are_in_precedence_order(self) -> None:
        assert SOURCES == ("token", "env", "default", "prompt")

    def test_a_source_that_is_not_one_of_them_is_refused(self) -> None:
        # The annotation says the source is one of four; the record checks anyway,
        # because a value that arrives from JSON or from an older caller has not been typed.
        with pytest.raises(ValueError, match=r"Origin\.source must be one of"):
            Origin("token", cast("Any", "somewhere"))

    def test_every_input_has_one_in_declaration_order(self) -> None:
        result = run(deploy_app(), "deploy", env={"MYAPP_TOKEN": CANARY, "DEMO_NOTE": "hi"})
        assert result.record == {"target": "default", "note": "env", "token": "env"}

    def test_the_order_is_the_order_the_handler_declares_them(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def order(ctx: Ctx, a: str = Option("1", help="A"), b: str = Option("2", help="B"), c: str = Option("3", help="C")) -> list[str]:
            """Name them back."""
            return [origin.name for origin in ctx.origins]

        assert run(app, "order").record == ["a", "b", "c"]

    def test_a_secret_input_is_marked_secret(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def show(ctx: Ctx, token: Secret[str] = Option(Secret("d"), env="MYAPP_TOKEN", help="Token")) -> dict[str, bool]:
            """Show the flag."""
            return {"secret": ctx.origin("token").secret}

        assert run(app, "show").record == {"secret": True}

    def test_a_plain_input_is_not_marked_secret(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def show(ctx: Ctx, name: str = Option("x", help="A name")) -> dict[str, bool]:
            """Show the flag."""
            return {"secret": ctx.origin("name").secret}

        assert run(app, "show").record == {"secret": False}

    def test_asking_about_an_input_the_command_does_not_take_is_a_usage_error(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def show(ctx: Ctx, name: str = Option("x", help="A name")) -> str:
            """Ask about something that is not an input."""
            return ctx.origin("nope").source

        result = run(app, "show")
        assert result.code == 2
        assert "has no input 'nope'" in result.err

    def test_a_factory_is_a_default(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def show(ctx: Ctx, tags: list[str] = Option(default_factory=list, help="Tags")) -> str:
            """Show the source."""
            return ctx.origin("tags").source

        assert run(app, "show").record == "default"


class TestTheValueCannotLeak:
    """AC4: a canary in the environment never appears in anything the framework writes."""

    def surfaces(self) -> dict[str, str]:
        """Everything a run of ``deploy`` writes or publishes, as text to search."""
        app = deploy_app()
        result = run(app, "--json", "deploy", env={"MYAPP_TOKEN": CANARY})
        return {
            "stdout": result.out,
            "stderr": result.err,
            "ir": str(app.ir()),
            "document": str(app.document()),
            "help": run(app, "deploy", "--help").out,
        }

    @pytest.mark.parametrize("surface", ["stdout", "stderr", "ir", "document", "help"])
    def test_the_canary_is_not_in_the_surface(self, surface: str) -> None:
        assert CANARY not in self.surfaces()[surface]

    def test_the_canary_is_not_in_the_failure_report_either(self) -> None:
        """A failure is the other way a value reaches a stream."""
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def blow(ctx: Ctx, token: Secret[str] = Option(env="MYAPP_TOKEN", help="Token")) -> str:
            """Fail after reading the token."""
            raise RuntimeError("the token was rejected")

        result = run(app, "--debug", "blow", env={"MYAPP_TOKEN": CANARY})
        assert result.code == 1
        assert CANARY not in result.err + result.out


# --- the scenarios of features/core/env.feature -----------------------------------


@given('the app "demo" with a command whose token may come from the environment', target_fixture="app")
def the_app_with_an_optional_token() -> App[Ctx]:
    """A command whose token is a secret, read from a variable, with a built-in default behind it."""
    built: App[Ctx] = App("demo", ctx=Ctx)

    @built.cmd
    def deploy(ctx: Ctx, token: Secret[str] = Option(Secret("built-in"), env="DEMO_TOKEN", help="The token")) -> dict[str, str]:
        """Say where the token came from."""
        return {"token": ctx.origin("token").source}

    return built


@given('the app "demo" with a command that needs a token from the environment', target_fixture="app")
def the_app_with_a_required_token() -> App[Ctx]:
    """A command with nothing to fall back on: the variable, or a prompt."""
    needed: App[Ctx] = App("demo", ctx=Ctx)

    @needed.cmd
    def deploy(ctx: Ctx, token: Secret[str] = Option(env="DEMO_TOKEN", help="The token")) -> dict[str, str]:
        """Say where the token came from."""
        return {"source": ctx.origin("token").source}

    return needed


@given('the app "demo" with a command that reports the origin of its token', target_fixture="app")
def the_app_that_reports_the_origin() -> App[Ctx]:
    """The whole record, as a command would return it."""
    reporting: App[Ctx] = App("demo", ctx=Ctx)

    @reporting.cmd
    def deploy(ctx: Ctx, token: Secret[str] = Option(env="DEMO_TOKEN", help="The token")) -> dict[str, object]:
        """Return the origin record itself."""
        origin = ctx.origin("token")
        return {"name": origin.name, "source": origin.source, "secret": origin.secret}

    return reporting


@when(parsers.parse('I run "{command}"'), target_fixture="result")
def i_run(run: Run, app: App[Ctx], command: str) -> Result:
    """Run a line with nothing in the environment."""
    code, records, out, err = run(app, *command.split())
    return Result(code, records, out, err)


@when(parsers.parse('I run "{command}" with {name}={value}'), target_fixture="result")
def i_run_with_variable(run: Run, app: App[Ctx], command: str, name: str, value: str) -> Result:
    """Run a line with one variable in the environment."""
    code, records, out, err = run(app, *command.split(), env={name: value})
    return Result(code, records, out, err)


@then(parsers.parse("the record is {text}"))
def the_record_is(result: Result, text: str) -> None:
    assert result.records == [json.loads(text)]
