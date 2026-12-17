"""Options and the rest of the line: where a value ends and a word begins.

Two bugs found while adding ``narthex explain``, both in the same place: the
rewrite that decides which tokens are words of a variadic did not know that an
option of the command consumes the token after it.

* ``demo show --target x check`` gave ``args=["x", "check"]`` -- the option's own
  value became the first word -- *and* ``target="x"``.
* ``demo show check --target x`` gave ``args=["check", "--target", "x"]``.

Run from the project root::

    pytest
"""

from __future__ import annotations

from typing import Any

from narthex import App, Argument, Option
from narthex.testing import run


def show() -> App[Any]:
    """An app whose one command takes a value option and then the rest of the line."""
    app: App[Any] = App("demo")

    @app.cmd
    def show(ctx: Any, args: list[str] = Argument(), /, *, target: str = Option(".", help="T")) -> dict[str, Any]:
        """Show."""
        return {"args": args, "target": target}

    return app


class TestAnOptionBeforeTheRestOfTheLine:
    def test_its_value_is_not_a_word(self) -> None:
        result = run(show(), "--json", "show", "--target", "x", "check")
        assert result.code == 0, result.err
        assert result.records == [{"args": ["check"], "target": "x"}]

    def test_a_switch_before_it_is_still_a_switch(self) -> None:
        result = run(show(), "--json", "show", "--json", "a")
        assert result.code == 0, result.err
        assert result.records == [{"args": ["a"], "target": "."}]

    def test_the_rest_of_the_line_does_not_take_a_later_option(self) -> None:
        """Once the words begin, an option of the command is still an option."""
        result = run(show(), "--json", "show", "a", "--target", "x")
        assert result.code == 0, result.err
        assert result.records == [{"args": ["a"], "target": "x"}]

    def test_after_a_double_dash_it_is_a_word_again(self) -> None:
        """``--`` is the promise that the line means what it says."""
        result = run(show(), "--json", "show", "--", "a", "--target", "x")
        assert result.code == 0, result.err
        assert result.records == [{"args": ["a", "--target", "x"], "target": "."}]
