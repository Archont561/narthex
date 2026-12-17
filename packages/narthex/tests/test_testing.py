"""``narthex.testing``: what an app's own tests run its commands with.

The harness the framework's scenarios use is public, so an app author's tests look
like the framework's own. These tests are that promise from the outside.

Run with::

    pytest
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

import narthex.testing
from narthex import App, AppContext, Depends, Secret
from narthex.testing import Result, run


def greeting() -> str:
    """A dependency to replace with a fake."""
    return "real"


def greeting_override() -> str:
    """The fake of ``greeting``."""
    return "fake"


def an_app() -> App[Any]:
    """An app with one command that returns a record, and one that prints a table."""
    app: App[Any] = App("demo")

    @app.cmd
    def total(amount: int, tax: int = 2) -> dict[str, Any]:
        """Add up an amount and its tax."""
        return {"amount": amount, "tax": tax, "total": amount + tax}

    @app.cmd
    def hello(greeting: str = Depends(greeting)) -> str:
        """Say what the dependency provides."""
        return greeting

    @app.cmd
    def stamp(ctx: AppContext[Any]) -> str:
        """The time the app's clock says."""
        return ctx.clock.isoformat()

    @app.cmd
    def table() -> list[dict[str, Any]]:
        """A record a renderer writes as a table."""
        return [{"name": "one", "value": 1}, {"name": "two", "value": 2}]

    return app


class TestRunning:
    """One command line in, what it produced out."""

    def test_run_gives_the_exit_code_the_records_and_both_streams(self) -> None:
        result = run(an_app(), "--json", "total", "10")
        assert isinstance(result, Result)
        assert result.code == 0
        assert result.record == {"amount": 10, "tax": 2, "total": 12}
        assert result.err == ""

    def test_out_is_what_a_human_reads(self) -> None:
        result = run(an_app(), "total", "10")
        assert "total:" in result.out
        assert "12" in result.out

    def test_a_refusal_is_the_exit_code_and_the_error_stream(self) -> None:
        result = run(an_app(), "total")
        assert result.code == 2
        assert result.err != ""

    def test_the_environment_is_empty_unless_given(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def env(ctx: AppContext[Any]) -> dict[str, str]:
            """What the app sees of the environment."""
            return dict(ctx.env)

        assert run(app, "--json", "env").record == {}
        assert run(app, "--json", "env", env={"A": "1"}).record == {"A": "1"}

    def test_stdin_answers_a_prompt(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def hello(name: str) -> str:
            """Say hello to whoever is asked for."""
            return f"hello {name}"

        result = run(app, "hello", stdin="Ada\n", interactive=True)
        assert result.code == 0
        assert result.records == ["hello Ada"]

    def test_record_is_the_one_record(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def many() -> list[str]:
            """A list, which is one record whose text is many lines."""
            return ["a", "b"]

        result = run(app, "many")
        assert result.records == [["a", "b"]]
        assert result.record == ["a", "b"]

    def test_record_says_so_when_there_is_not_one(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def quiet() -> None:
            """Return nothing at all."""

        result = run(app, "quiet")
        with pytest.raises(LookupError, match="0 records"):
            result.record  # noqa: B018


class TestDeterminism:
    """What a test fixes so that it says the same thing twice."""

    def test_replace_gives_a_dependency_a_fake(self) -> None:
        result = run(an_app(), "--json", "hello", replace={greeting: greeting_override})
        assert result.record == "fake"

    def test_the_fake_is_put_back_when_the_run_is_over(self) -> None:
        app = an_app()
        run(app, "--json", "hello", replace={greeting: greeting_override})
        assert app.dependency_overrides == {}
        assert run(app, "--json", "hello").record == "real"

    def test_a_fake_that_was_there_before_the_run_is_still_there_after_it(self) -> None:
        app = an_app()
        app.dependency_overrides[greeting] = lambda: "installed"
        run(app, "--json", "hello", replace={greeting: greeting_override})
        assert app.dependency_overrides[greeting]() == "installed"

    def test_width_fixes_the_terminal_width(self) -> None:
        narrow = run(an_app(), "table", width=40)
        wide = run(an_app(), "table", width=120)
        widest = max(len(line) for line in wide.out.splitlines())
        assert max(len(line) for line in narrow.out.splitlines()) <= widest

    def test_width_is_put_back_when_the_run_is_over(self) -> None:
        import os

        before = os.environ.get("COLUMNS")
        run(an_app(), "table", width=40)
        assert os.environ.get("COLUMNS") == before

    def test_clock_fixes_the_time_the_app_reads(self) -> None:
        when = datetime(2026, 12, 3, 10, 0, 0)
        assert run(an_app(), "--json", "stamp", clock=lambda: when).record == when.isoformat()

    def test_clock_is_put_back_when_the_run_is_over(self) -> None:
        app = an_app()
        before = app.clock
        run(app, "stamp", clock=lambda: datetime(2026, 12, 3))
        assert app.clock is before


class TestPublic:
    """The API is importable from the one place, and is the whole of what it offers."""

    def test_the_names_are_what_the_package_says(self) -> None:
        assert narthex.testing.__all__ == ["Result", "run"]

    def test_testing_is_a_single_module_not_a_one_file_package(self) -> None:
        assert Path(narthex.testing.__file__).name == "testing.py"
        assert not hasattr(narthex.testing, "__path__")

    def test_a_secret_comes_back_redacted(self) -> None:
        app: App[Any] = App("demo")

        @app.cmd
        def deploy(token: Secret[str]) -> dict[str, Any]:
            """Deploy with a token."""
            return {"token": token}

        result = run(app, "--json", "deploy", "s3cret")
        assert "s3cret" not in result.out
        assert "s3cret" not in result.err
