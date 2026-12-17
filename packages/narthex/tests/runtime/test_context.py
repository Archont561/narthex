"""Context helpers that ask the user something in the middle of a command: ``ctx.pick``.

An ``Enum``-typed input already prompts with a list of its values. ``ctx.pick``
is the same question asked wherever the handler needs the answer, and it hands
back the member. Run with::

    pytest
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum, StrEnum
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, AppContext, Field
from tests.support import Result, Run

scenarios("runtime/prompts.feature")


class Environment(StrEnum):
    """A string enum: the name and the value of a member are the same text."""

    dev = "dev"
    staging = "staging"
    prod = "prod"


class Code(Enum):
    """An int enum: what the list shows is the value, not the member's name."""

    OK = 200
    GONE = 410


NOT_OPTIONS = "ctx.pick takes an Enum class or a sequence of options"


Pick = Callable[["Ctx"], Any]


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


def pick_a_string(ctx: Ctx) -> Any:
    return ctx.pick("abc")


def pick_a_type(ctx: Ctx) -> Any:
    return ctx.pick(int)


def pick_nothing(ctx: Ctx) -> Any:
    return ctx.pick(list[str]())


def pick_a_default_that_is_no_option(ctx: Ctx) -> Any:
    return ctx.pick(Environment, default="nope")


def app_with(fn: Pick) -> App[Any]:
    """A one-command app whose ``go`` command returns ``fn(ctx)``."""
    app = App("probe", ctx=Ctx)

    @app.cmd
    def go(ctx: Ctx) -> Any:
        return fn(ctx)

    return app


class TestPick:
    def test_an_enum_lists_its_members_and_takes_the_value(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.pick(Environment)), "go", stdin="staging\n", interactive=True)
        assert (code, records, out) == (0, ["staging"], "staging\n")
        assert err == "Environment\n  1) dev\n  2) staging\n  3) prod\nChoose: "

    def test_the_number_of_a_row(self, run: Run) -> None:
        code, records, _, _ = run(app_with(lambda ctx: ctx.pick(Environment)), "go", stdin="3\n", interactive=True)
        assert (code, records) == (0, ["prod"])

    @pytest.mark.parametrize(
        "answer",
        [
            pytest.param("410\n", id="410"),
            pytest.param("GONE\n", id="GONE"),
        ],
    )
    def test_the_value_or_the_name_of_a_member(self, run: Run, answer: str) -> None:
        code, records, _, err = run(app_with(lambda ctx: ctx.pick(Code).name), "go", stdin=answer, interactive=True)
        assert (code, records) == (0, ["GONE"])
        assert err == "Code\n  1) 200\n  2) 410\nChoose: "

    def test_an_unknown_answer_is_refused_and_asked_again(self, run: Run) -> None:
        code, records, _, err = run(app_with(lambda ctx: ctx.pick(Environment)), "go", stdin="nope\ndev\n", interactive=True)
        assert (code, records) == (0, ["dev"])
        assert "'nope' is not one of dev, staging, prod\n" in err

    def test_the_message_heads_the_list(self, run: Run) -> None:
        _, _, _, err = run(
            app_with(lambda ctx: ctx.pick(Environment, message="Which backend?")),
            "go",
            stdin="1\n",
            interactive=True,
        )
        assert err == "Which backend?\n  1) dev\n  2) staging\n  3) prod\nChoose: "

    def test_the_result_is_the_member_itself(self, run: Run) -> None:
        _, records, _, _ = run(app_with(lambda ctx: ctx.pick(Environment) is Environment.prod), "go", stdin="prod\n", interactive=True)
        assert records == [True]

    def test_the_default_is_used_without_a_terminal(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.pick(Environment, default=Environment.dev)), "go")
        assert (code, records, out, err) == (0, ["dev"], "dev\n", "")

    @pytest.mark.parametrize(
        "default",
        [
            pytest.param(Code.GONE, id="member"),
            pytest.param(410, id="value"),
            pytest.param("GONE", id="name"),
        ],
    )
    def test_the_default_may_be_the_value_or_the_name_of_a_member(self, run: Run, default: Any) -> None:
        _, records, _, _ = run(app_with(lambda ctx: ctx.pick(Code, default=default).name), "go")
        assert records == ["GONE"]

    def test_without_a_terminal_and_without_a_default_it_is_a_usage_error(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.pick(Environment)), "go")
        assert (code, records, out) == (2, [], "")
        assert "error: missing answer to 'Environment'" in err

    def test_any_sequence_of_options(self, run: Run) -> None:
        code, records, _, err = run(app_with(lambda ctx: ctx.pick(["draft", "open"], message="State")), "go", stdin="2\n", interactive=True)
        assert (code, records) == (0, ["open"])
        assert err == "State\n  1) draft\n  2) open\nChoose: "

    def test_a_sequence_defaults_to_the_heading_choose(self, run: Run) -> None:
        _, _, _, err = run(app_with(lambda ctx: ctx.pick(("a", "b"))), "go", stdin="1\n", interactive=True)
        assert err == "Choose\n  1) a\n  2) b\nChoose: "

    @pytest.mark.parametrize(
        "fn, message",
        [
            pytest.param(pick_a_string, NOT_OPTIONS, id="a-string"),
            pytest.param(pick_a_type, NOT_OPTIONS, id="a-type"),
            pytest.param(pick_nothing, "ctx.pick needs at least one option", id="an-empty-list"),
            pytest.param(pick_a_default_that_is_no_option, "ctx.pick: 'nope' is not one of the options", id="a-default-that-is-no-option"),
        ],
    )
    def test_a_bad_declaration_is_a_type_error(self, run: Run, fn: Pick, message: str) -> None:
        code, records, out, err = run(app_with(fn), "go")
        assert (code, records, out) == (1, [], "")
        assert f"TypeError: {message}" in err


class TestAsk:
    def test_it_returns_the_line_typed(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.ask("Customer")), "go", stdin="  acme \n", interactive=True)
        assert (code, records, out) == (0, ["acme"], "acme\n")
        assert err == "Customer: "

    def test_an_empty_line_gives_the_default(self, run: Run) -> None:
        _, records, _, err = run(app_with(lambda ctx: ctx.ask("How many?", default="1")), "go", stdin="\n", interactive=True)
        assert records == ["1"]
        assert err == "How many? [1]: "

    def test_the_default_is_used_without_a_terminal(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.ask("Customer", default="acme")), "go")
        assert (code, records, out, err) == (0, ["acme"], "acme\n", "")

    def test_without_a_terminal_and_without_a_default_it_is_a_usage_error(self, run: Run) -> None:
        code, records, out, err = run(app_with(lambda ctx: ctx.ask("Customer")), "go")
        assert (code, records, out) == (2, [], "")
        assert "error: missing answer to 'Customer'" in err

    def test_an_empty_answer_without_a_default_is_asked_again(self, run: Run) -> None:
        _, records, _, err = run(app_with(lambda ctx: ctx.ask("Customer")), "go", stdin="\nacme\n", interactive=True)
        assert records == ["acme"]
        assert "answer to 'Customer' is required\n" in err


class TestPrompts:
    def test_a_prompted_enum_input_hands_the_member_to_the_handler(self, run: Run) -> None:
        app = App("probe", ctx=Ctx)

        @app.cmd
        def go(state: Environment = Field(prompt="State")) -> str:
            return "member" if state is Environment.staging else type(state).__name__

        code, records, out, err = run(app, "go", stdin="staging\n", interactive=True)
        assert (code, records, out) == (0, ["member"], "member\n")
        assert err == "State\n  1) dev\n  2) staging\n  3) prod\nChoose: "


@given("a command that picks an Environment", target_fixture="app")
def a_command_that_picks_an_environment() -> App[Any]:
    return app_with(lambda ctx: ctx.pick(Environment))


@given("a command that picks an Environment with the default dev", target_fixture="app")
def a_command_that_picks_an_environment_with_a_default() -> App[Any]:
    return app_with(lambda ctx: ctx.pick(Environment, default=Environment.dev))


@given("a command that asks for a Customer", target_fixture="app")
def a_command_that_asks_for_a_customer() -> App[Any]:
    return app_with(lambda ctx: ctx.ask("Customer"))


@given('a command that asks for a Customer with the default "acme"', target_fixture="app")
def a_command_that_asks_for_a_customer_with_a_default() -> App[Any]:
    return app_with(lambda ctx: ctx.ask("Customer", default="acme"))


@when(parsers.parse('the user answers "{answer}" on the terminal'), target_fixture="result")
def the_user_answers(run: Run, app: App[Any], answer: str) -> Result:
    return Result(*run(app, "go", stdin=answer.replace("\\n", "\n") + "\n", interactive=True))


@when("the user answers nothing on the terminal", target_fixture="result")
def the_user_answers_nothing(run: Run, app: App[Any]) -> Result:
    return Result(*run(app, "go", stdin="\n", interactive=True))


@when("there is no terminal", target_fixture="result")
def there_is_no_terminal(run: Run, app: App[Any]) -> Result:
    return Result(*run(app, "go"))


@then(parsers.parse('the question was "{text}"'))
def the_question_was(result: Result, text: str) -> None:
    assert result.err == text.replace("\\n", "\n")


@then(parsers.parse('the refusal says "{text}"'))
def the_refusal_says(result: Result, text: str) -> None:
    assert text in result.err
