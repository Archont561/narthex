"""Walking a command line: which node the words name, and what the walk cannot take.

The walk is the one reading of a command line: ``resolve`` runs it and refuses
what it cannot place, ``cursor`` runs it for a line still being typed. These
tests pin the walk itself, below both, so a change in either is seen here first.

Run with::

    pytest
"""

from __future__ import annotations

from typing import Any

from narthex import App
from narthex.runtime.argv import cursor, walk


def an_app() -> App[Any]:
    """An app with one command of its own, and a sub-app with one of its own."""
    app: App[Any] = App("probe")

    @app.cmd
    def prune(state: str = "open", verbose: bool = False) -> None:
        """Prune."""

    sub: App[Any] = App("sub")
    app.include(sub)

    @sub.cmd
    def show(verbose: bool = False) -> None:
        """Show."""

    return app


class TestWalk:
    """The words a line names, and the root flags stepped over on the way."""

    def test_a_command_word_ends_the_walk_and_hands_over_its_input(self) -> None:
        walked = walk(an_app().tree(), ["prune", "--state", "open"])
        assert walked.node.path == ("probe", "prune")
        assert walked.tokens == ["--state", "open"]
        assert walked.stuck is None

    def test_a_root_flag_stands_anywhere_and_is_not_the_commands_input(self) -> None:
        walked = walk(an_app().tree(), ["--json", "prune", "--state", "open"])
        assert walked.node.path == ("probe", "prune")
        assert walked.tokens == ["--json", "--state", "open"]

    def test_a_group_word_descends(self) -> None:
        walked = walk(an_app().tree(), ["sub", "show"])
        assert walked.node.path == ("probe", "sub", "show")

    def test_an_option_that_is_nobodys_ends_the_walk_by_name(self) -> None:
        walked = walk(an_app().tree(), ["--jsn", "prune"])
        assert walked.stuck == "--jsn"
        assert walked.node.path == ("probe",)

    def test_a_command_may_be_given_its_own_option_before_its_word_is_read(self) -> None:
        walked = walk(an_app().tree(), ["--verbose", "prune", "--state", "open"], last=True)
        assert walked.stuck == "--verbose"
        assert walked.node.path == ("probe", "prune")
        assert walked.tokens == ["--verbose", "--state", "open"]

    def test_a_help_flag_ends_the_walk_where_it_stands(self) -> None:
        assert walk(an_app().tree(), ["sub", "--help", "show"]).help is True


class TestCursor:
    """What the word still being typed is, past an option the walk cannot place yet."""

    def test_an_option_before_the_word_still_completes_the_word(self) -> None:
        at = cursor(an_app().tree(), ["--verbose", "sub", "show", ""])
        assert (at.kind, at.node.path) == ("name", ("probe", "sub", "show"))

    def test_a_line_that_already_names_nothing_completes_nothing(self) -> None:
        assert cursor(an_app().tree(), ["sub", "nope", ""]).kind == "none"

    def test_an_option_that_names_nothing_still_says_where_the_line_was_read(self) -> None:
        at = cursor(an_app().tree(), ["--verbose", "nope", ""])
        assert (at.kind, at.node.path) == ("name", ("probe",))

    def test_the_word_typed_so_far_is_the_prefix(self) -> None:
        at = cursor(an_app().tree(), ["s"])
        assert (at.kind, at.prefix) == ("name", "s")

    def test_the_word_after_an_option_is_that_options_value(self) -> None:
        at = cursor(an_app().tree(), ["prune", "--state", "op"])
        assert (at.kind, at.prefix) == ("value", "op")
        assert at.input is not None
        assert at.input.name == "state"

    def test_the_tail_of_an_equals_sign_is_the_value_too(self) -> None:
        at = cursor(an_app().tree(), ["prune", "--state=o"])
        assert (at.kind, at.prefix) == ("value", "o")
