"""Errors: the exit status an app may not take, and what a collision says.

An app declares its own failure as a subclass of one of the framework's errors.
It may pick any exit status except the ones the engine answers with -- 0, 2, 130
and 141 -- because a caller could not tell such a failure from the framework's
own. The refusal happens when the class is declared, not when it is raised.

Run from the project root::

    pytest
"""

from __future__ import annotations

from typing import cast

import pytest
from pytest_bdd import parsers, scenarios, then, when

from narthex.core.errors import OWED_CODES, Conflict, NarthexError, UsageError


class TestAnAppMayChooseItsOwnStatus:
    """Any status that is not the engine's own."""

    @pytest.mark.parametrize("code", [1, 3, 4, 5, 7, 64, 255])
    def test_a_status_the_engine_does_not_own_is_accepted(self, code: int) -> None:
        error = cast("type[NarthexError]", type(f"E{code}", (NarthexError,), {"exit_code": code}))
        assert error.exit_code == code

    def test_inheriting_a_status_without_naming_it_is_not_a_collision(self) -> None:
        class StillUsage(UsageError):
            """A new kind of usage failure: it fails for the same reason UsageError does."""

        assert StillUsage.exit_code == 2

    def test_a_new_kind_of_conflict_keeps_the_conflict_status(self) -> None:
        class AlreadySent(Conflict):
            """A new kind of conflict, which exits the way every conflict does."""

        assert AlreadySent.exit_code == 5


class TestAnAppMayNotTakeTheEnginesOwnStatus:
    """0, 2, 130 and 141 belong to the engine."""

    @pytest.mark.parametrize("code", sorted(OWED_CODES))
    def test_naming_one_of_the_engines_statuses_is_refused_when_the_class_is_declared(self, code: int) -> None:
        with pytest.raises(TypeError):
            type(f"E{code}", (NarthexError,), {"exit_code": code})

    @pytest.mark.parametrize("code", sorted(OWED_CODES))
    def test_the_refusal_says_what_the_framework_uses_that_status_for(self, code: int) -> None:
        with pytest.raises(TypeError) as caught:
            type(f"E{code}", (NarthexError,), {"exit_code": code})
        message = str(caught.value)
        assert message.startswith(f"E{code}.exit_code is {code}")
        assert OWED_CODES[code] in message

    def test_the_refusal_says_what_the_app_may_do_instead(self) -> None:
        with pytest.raises(TypeError) as caught:
            type("E2", (NarthexError,), {"exit_code": 2})
        assert "choose another code" in str(caught.value)

    def test_it_applies_to_a_new_kind_under_a_framework_error(self) -> None:
        """Not only a direct subclass of the base: any app error, at any depth."""
        with pytest.raises(TypeError):
            type("E130", (UsageError,), {"exit_code": 130})


class TestTheFrameworkDefinesItsOwnStatuses:
    """The four statuses have a name each, and the framework's classes take them."""

    def test_the_engines_statuses_are_named(self) -> None:
        assert sorted(OWED_CODES) == [0, 2, 130, 141]

    def test_a_usage_error_is_the_frameworks_second_status(self) -> None:
        assert UsageError.exit_code == 2

    def test_the_base_carries_the_plain_failure_status(self) -> None:
        assert NarthexError.exit_code == 1


# --- the scenarios of features/core/errors.feature ---------------------------------


@pytest.fixture
def declared() -> dict[str, object]:
    """What the last declaration of these examples came to."""
    return {}


@when(parsers.parse("an app declares a failure with exit status {code:d}"))
def declare_with_status(declared: dict[str, object], code: int) -> None:
    try:
        declared["error"] = type(f"E{code}", (NarthexError,), {"exit_code": code})
    except TypeError as refused:
        declared["refusal"] = refused


@when("an app declares a new kind of usage failure that names no status")
def declare_kind_of_usage(declared: dict[str, object]) -> None:
    class StillUsage(UsageError):
        """A new kind of usage failure."""

    declared["error"] = StillUsage


@then(parsers.parse("the failure is accepted with status {code:d}"))
def accepted(declared: dict[str, object], code: int) -> None:
    assert cast("type[NarthexError]", declared["error"]).exit_code == code


@then("the declaration is refused")
def refused(declared: dict[str, object]) -> None:
    assert isinstance(declared["refusal"], TypeError)


@then(parsers.parse('the refusal says "{text}"'))
def refusal_says(declared: dict[str, object], text: str) -> None:
    assert text in str(declared["refusal"])


scenarios("core/errors.feature")
