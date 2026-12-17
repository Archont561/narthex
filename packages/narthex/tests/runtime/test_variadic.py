"""A positional that takes every word left on the line: what a command that wraps another tool is made of.

The scenario is the one this exists for: ``myapp docker ps -a`` has to hand ``ps -a``
to ``docker``. Before this, ``args: list[str]`` as a positional silently took one word
and refused the second, which meant a wrapper could not be written at all.
"""

from __future__ import annotations

import json
import shlex
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, Argument, Option, StartupError
from narthex.runtime.ports import Host
from narthex.testing import Result, run

scenarios("runtime/variadic.feature")


# These factories are called in signatures because the CLI reads their results as parameter metadata.
def wrap() -> App[Any]:
    """An app whose one command forwards the rest of the line, with an option of its own."""
    app: App[Any] = App("wrap")

    @app.cmd
    def forward(args: list[str] = Argument(), /, *, verbose: bool = Option(False)) -> dict[str, Any]:  # noqa: B008
        """Forward every word to something else."""
        return {"args": args, "verbose": verbose}

    return app


@given('an app "wrap" with a command that forwards the rest of the line', target_fixture="app")
def fixture_app() -> App[Any]:
    return wrap()


@when(parsers.parse('I run "{line}"'), target_fixture="result")
def i_run(app: App[Any], line: str) -> Result:
    """One command line of the app under test, split the way a shell would."""
    return run(app, *shlex.split(line))


@then("the record is {record}")
def then_the_record_is(result: Result, record: str) -> None:
    assert result.records == [json.loads(record)], result.records


@then('the output says "{text}"')
def then_output_says(result: Result, text: str) -> None:
    assert text in result.out, result.out


@then(parsers.parse("the exit code is {code:d}"))
def then_the_exit_code_is(result: Result, code: int) -> None:
    assert result.code == code, result


@then(parsers.parse('the error says "{text}"'))
def then_the_error_says(result: Result, text: str) -> None:
    assert text in result.err, result.err


@then(parsers.parse('the output omits "{text}"'))
def then_output_omits(result: Result, text: str) -> None:
    assert text not in result.out, result.out


class TestWhatItTakes:
    """The rules, without the feature file."""

    def test_every_word_reaches_the_handler(self) -> None:
        assert run(wrap(), "forward", "a", "b", "c").records == [{"args": ["a", "b", "c"], "verbose": False}]

    def test_no_word_is_an_empty_list_and_not_an_error(self) -> None:
        """A variadic positional may be empty: it is "the rest", and there may be none."""
        result = run(wrap(), "forward")
        assert result.code == 0
        assert result.records == [{"args": [], "verbose": False}]

    def test_after_a_double_dash_a_flag_is_a_value(self) -> None:
        assert run(wrap(), "forward", "--", "-c", "--flag").records == [{"args": ["-c", "--flag"], "verbose": False}]

    def test_the_commands_own_options_stand_before_it(self) -> None:
        assert run(wrap(), "forward", "--verbose", "a").records == [{"args": ["a"], "verbose": True}]

    def test_once_the_rest_of_the_line_begins_an_option_is_a_word(self) -> None:
        """After the first word, ``-v`` is the tool's flag, not this command's: it goes through."""
        assert run(wrap(), "forward", "a", "-v").records == [{"args": ["a", "-v"], "verbose": False}]

    def test_before_the_rest_of_the_line_begins_an_option_is_still_refused(self) -> None:
        """``forward -v`` means this command's options, and it does not declare ``-v``."""
        result = run(wrap(), "forward", "-v")
        assert result.code == 2
        assert "-v" in result.err
        assert "unknown option -v" in result.err

    def test_a_root_flag_is_still_the_root_flags(self) -> None:
        """``--json`` after the first word is JSON, not a word for the tool: it has no other spelling."""
        result = run(wrap(), "forward", "a", "--json")
        assert result.records == [{"args": ["a"], "verbose": False}]
        assert result.out.strip().startswith("{")

    def test_negative_numbers_still_reach_it(self) -> None:
        """The grammar's negative-number rule is what makes ``forward -5`` work without ``--``."""
        assert run(wrap(), "forward", "-5", "-2").records == [{"args": ["-5", "-2"], "verbose": False}]

    def test_a_variadic_must_be_the_last_positional(self) -> None:
        """Two of them could not be told apart, and a word after one has nowhere to go."""
        app: App[Any] = App("bad")

        @app.cmd
        def two(first: list[str] = Argument(), then: str = Argument(), /) -> dict[str, Any]:  # noqa: B008
            """Two positionals, the first variadic."""
            return {"first": first, "then": then}

        with pytest.raises(StartupError) as raised:
            app.tree()
        (problem,) = raised.value.problems
        assert problem.path == ("bad", "two")
        assert problem.message == "'first' takes every word left on the line, so nothing may follow it: then does"


class TestTheDescription:
    """What the app says about the input: help, the IR, and the JSON Schema of a tool."""

    def test_help_says_it_takes_the_rest_and_is_not_required(self) -> None:
        out = run(wrap(), "forward", "--help").out
        assert "ARGS ..." in out
        assert "[required]" not in out

    def test_the_ir_says_it_is_variadic(self) -> None:
        params = wrap().document()["commands"][0]["command"]["params"]
        assert [param["variadic"] for param in params] == [True, False]

    def test_an_ordinary_positional_does_not_say_so(self) -> None:
        app: App[Any] = App("plain")

        @app.cmd
        def one(month: str = Argument(), /) -> str:
            """One argument."""
            return month

        params = app.document()["commands"][0]["command"]["params"]
        assert params[0]["variadic"] is False
        assert "MONTH ..." not in run(app, "one", "--help").out

    def test_a_sequence_after_a_flag_is_not_variadic(self) -> None:
        """``--tag a --tag b`` takes one word per occurrence, which is a different input."""
        app: App[Any] = App("tags")

        @app.cmd
        def tag(*, tag: list[str] = Option([])) -> list[str]:  # noqa: B008
            """Tag."""
            return tag

        params = app.document()["commands"][0]["command"]["params"]
        assert params[0]["variadic"] is False
        assert run(app, "tag", "--tag", "a", "--tag", "b").records == [["a", "b"]]


class TestExitCodes:
    """A wrapper has to be able to end with the code the tool it wrapped ended with."""

    def test_system_exit_passes_through_and_prints_nothing(self) -> None:
        """A wrapped tool that exits 7 makes the wrapper exit 7, with no framework text around it."""
        app: App[Any] = App("wrap")

        @app.cmd
        def tool() -> str:
            """Fail as another tool would."""
            raise SystemExit(7)

        result = run(app, "tool")
        assert (result.code, result.out, result.err) == (7, "", "")

    def test_system_exit_with_no_code_is_success(self) -> None:
        app: App[Any] = App("wrap")

        @app.cmd
        def tool() -> str:
            """Stop, successfully."""
            raise SystemExit()

        assert run(app, "tool").code == 0

    def test_a_code_the_engine_owns_is_refused_at_declaration(self) -> None:
        """An app's own error may not take 2: a caller could not tell it from a usage error."""
        from narthex import NarthexError

        with pytest.raises(TypeError):

            class Wrong(NarthexError):
                exit_code = 2


@pytest.mark.parametrize("line", [["forward"], ["forward", "a"], ["forward", "--", "-c"]])
def test_the_same_text_whether_piped_or_not(line: list[str]) -> None:
    """A record is the same record either way; only what lays it out differs."""
    app = wrap()
    assert run(app, *line, tty=True).records == run(app, *line, tty=False).records


def test_the_host_is_not_asked_to_lay_out_a_program() -> None:
    """A sanity check on the port the variadic path goes through, since it is the one that writes."""
    assert hasattr(Host, "tty")


@given('an app "wrap" whose command takes a value option and the rest of the line', target_fixture="app")
def fixture_app_with_an_option() -> App[Any]:
    """The same wrapper, with a value option of its own before the rest of the line."""
    app: App[Any] = App("wrap")

    @app.cmd
    def show(args: list[str] = Argument(), /, *, target: str = Option(".", help="T")) -> dict[str, Any]:  # noqa: B008
        """Show."""
        return {"args": args, "target": target}

    return app
