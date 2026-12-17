"""Vocabulary: the flag, environment and display names derived from the name of a command or an input.

Run from the project root::

    pytest
"""

from __future__ import annotations

import re

import hypothesis
from hypothesis import strategies as st

from narthex.core import vocabulary

NAMES = st.from_regex(r"[A-Za-z0-9][A-Za-z0-9._-]{0,15}", fullmatch=True)
"""Any name the framework accepts: what ``valid_name`` says yes to."""


class TestGlobalOptions:
    def test_every_root_flag_the_parser_accepts_has_a_help_row(self) -> None:
        parser_flags = {*vocabulary.GLOBAL_SWITCHES, *vocabulary.GLOBAL_ALIASES, *vocabulary.GLOBAL_VALUE_FLAGS, vocabulary.VERSION_FLAG}
        help_flags = {spelling for row, _ in vocabulary.GLOBAL_HELP for spelling in row.replace(",", "").split() if spelling.startswith("-")}
        assert parser_flags <= help_flags


class TestProperties:
    """What holds of every name, not only of the ones a test vocabulary."""

    @hypothesis.given(text=st.text())
    def test_kebab_of_a_kebab_name_is_the_same_name(self, text: str) -> None:
        assert vocabulary.kebab(vocabulary.kebab(text)) == vocabulary.kebab(text)

    @hypothesis.given(name=NAMES)
    def test_the_kebab_of_a_name_is_a_name(self, name: str) -> None:
        assert vocabulary.valid_name(vocabulary.kebab(name))

    @hypothesis.given(name=NAMES)
    def test_the_flag_of_a_name_is_a_name(self, name: str) -> None:
        flag = vocabulary.flag_name(name)
        assert flag.startswith("--")
        assert vocabulary.valid_name(flag[2:])

    @hypothesis.given(name=NAMES)
    def test_the_environment_prefix_of_a_name_is_upper_case(self, name: str) -> None:
        assert re.fullmatch(r"[A-Z0-9_]+", vocabulary.env_prefix(name)) is not None

    @hypothesis.given(name=NAMES)
    def test_a_name_is_shown_as_a_phrase(self, name: str) -> None:
        shown = vocabulary.humanize(name)
        assert shown == shown.capitalize()
        assert not {"_", "-"} & set(shown)
