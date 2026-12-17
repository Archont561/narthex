"""Conversions: what each conversion makes of a command-line token and of a JSON value, and the forms that follow it.

Run from the project root::

    pytest
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any, Literal

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import UsageError
from narthex.core.conversion import convert, convert_json, converter, default_json, kind_of, schema
from tests.core.conversion.support import Level, Money, State, Temperature, money_conversion
from tests.expressions import evaluate_expression
from tests.support import JSON

scenarios("core/conversion.feature")


class TestTokens:
    """``convert``: a command-line token to the value of the annotation."""

    @pytest.mark.parametrize(
        "annotation, raw, expected",
        [
            pytest.param(bool, "true", True, id="bool-true"),
            pytest.param(bool, "1", True, id="bool-1"),
            pytest.param(bool, "YES", True, id="bool-YES"),
            pytest.param(bool, " on ", True, id="bool-on"),
            pytest.param(bool, "false", False, id="bool-false"),
            pytest.param(bool, "0", False, id="bool-0"),
            pytest.param(bool, "off", False, id="bool-off"),
            pytest.param(State, "open", State.open, id="enum"),
            pytest.param(Literal["a", "b"], "b", "b", id="literal"),
            pytest.param(int, "12", 12, id="int"),
            pytest.param(int, "-3", -3, id="negative-int"),
            pytest.param(float, "1.5", 1.5, id="float"),
            pytest.param(Decimal, "1.50", Decimal("1.50"), id="decimal"),
            pytest.param(str, "x", "x", id="str"),
            pytest.param(Path, "a/b", Path("a/b"), id="path"),
            pytest.param(PurePosixPath, "a/b", PurePosixPath("a/b"), id="pure-path"),
            pytest.param(int | None, "5", 5, id="optional-int"),
            pytest.param(State | None, "draft", State.draft, id="optional-enum"),
            pytest.param(Money, "x", "x", id="own-type"),
            pytest.param(complex, "1+2j", "1+2j", id="fallback"),
        ],
    )
    def test_what_each_conversion_makes_of_a_token(self, annotation: Any, raw: str, expected: Any) -> None:
        assert convert(annotation, raw, what="--thing") == expected

    @pytest.mark.parametrize(
        "annotation, raw, message",
        [
            pytest.param(bool, "maybe", "'maybe' is not a boolean", id="bool"),
            pytest.param(State, "nope", "'nope' is not one of ['draft', 'open', 'paid']; did you mean 'open'?", id="enum"),
            pytest.param(Level, "2", "'2' is not one of [1, 2]; did you mean '2'?", id="int-enum"),
            pytest.param(Literal["a", "b"], "c", "'c' is not one of ['a', 'b']", id="literal"),
            pytest.param(int, "x", "invalid literal for int() with base 10: 'x'", id="int"),
            pytest.param(float, "x", "could not convert string to float: 'x'", id="float"),
            pytest.param(Decimal, "many", "'many' is not a number", id="decimal"),
        ],
    )
    def test_what_each_conversion_refuses(self, annotation: Any, raw: str, message: str) -> None:
        with pytest.raises(UsageError) as caught:
            convert(annotation, raw, what="--thing")
        assert str(caught.value) == f"invalid value for --thing: {message}"


class TestJson:
    """``convert_json``: an MCP tool argument to the value of the annotation."""

    @pytest.mark.parametrize(
        "annotation, value, expected",
        [
            pytest.param(bool, True, True, id="bool-true"),
            pytest.param(bool, False, False, id="bool-false"),
            pytest.param(bool, "yes", True, id="bool-yes"),
            pytest.param(bool, "no", False, id="bool-no"),
            pytest.param(int, 12, 12, id="int"),
            pytest.param(int, "12", 12, id="int-from-string"),
            pytest.param(float, 1, 1.0, id="float-from-int"),
            pytest.param(float, 1.5, 1.5, id="float"),
            pytest.param(float, "1.5", 1.5, id="float-from-string"),
            pytest.param(Decimal, 1.5, Decimal("1.5"), id="decimal-from-float"),
            pytest.param(Decimal, 2, Decimal("2"), id="decimal-from-int"),
            pytest.param(Decimal, "1.50", Decimal("1.50"), id="decimal-from-string"),
            pytest.param(str, "x", "x", id="str"),
            pytest.param(Path, "a/b", Path("a/b"), id="path"),
            pytest.param(State, "open", State.open, id="enum"),
            pytest.param(Level, 2, Level.high, id="int-enum"),
            pytest.param(Literal["a", "b"], "b", "b", id="str-literal"),
            pytest.param(Literal["a", 2], 2, 2, id="mixed-literal"),
            pytest.param(list[int], [1, "2"], [1, 2], id="list-of-int"),
            pytest.param(list[State], ["open", "paid"], [State.open, State.paid], id="list-of-enum"),
            pytest.param(list[str], ["a"], ["a"], id="list-of-str"),
            pytest.param(list[Path], ["a/b"], [Path("a/b")], id="list-of-path"),
            pytest.param(Money, {"amount": "1"}, {"amount": "1"}, id="own-type"),
        ],
    )
    def test_what_each_conversion_makes_of_a_json_value(self, annotation: Any, value: Any, expected: Any) -> None:
        assert convert_json(annotation, value, what="thing") == expected

    @pytest.mark.parametrize(
        "annotation, value, message",
        [
            pytest.param(bool, 1, "expected a boolean", id="bool-is-not-int"),
            pytest.param(int, True, "expected an integer", id="int-is-not-bool"),
            pytest.param(int, 1.5, "expected an integer", id="int-is-not-float"),
            pytest.param(int, [], "expected an integer", id="int-is-not-list"),
            pytest.param(int, None, "expected an integer", id="int-is-not-null"),
            pytest.param(float, True, "expected a number", id="float-is-not-bool"),
            pytest.param(float, [], "expected a number", id="float-is-not-list"),
            pytest.param(Decimal, True, "expected a number", id="decimal-is-not-bool"),
            pytest.param(Decimal, "many", "'many' is not a number", id="decimal-is-not-number"),
            pytest.param(str, 1, "expected a string", id="str-is-not-int"),
            pytest.param(Path, 1, "expected a string", id="path-is-not-int"),
            pytest.param(State, 1, "1 is not one of ['draft', 'open', 'paid']", id="enum-is-not-int"),
            pytest.param(Level, "2", "'2' is not one of [1, 2]; did you mean '2'?", id="int-enum-is-not-str"),
            pytest.param(Literal["a", "b"], 1, "1 is not one of ['a', 'b']", id="str-literal-is-not-int"),
            pytest.param(Literal[1, 2], True, "True is not one of [1, 2]", id="int-literal-is-not-bool"),
            pytest.param(int, "x", "invalid literal for int() with base 10: 'x'", id="int-is-not-str"),
            pytest.param(list[int], "x", "expected a list", id="list-is-not-str"),
            pytest.param(list[int], [1, "x"], "invalid literal for int() with base 10: 'x'", id="list-item"),
        ],
    )
    def test_what_each_conversion_refuses(self, annotation: Any, value: Any, message: str) -> None:
        with pytest.raises(UsageError) as caught:
            convert_json(annotation, value, what="thing")
        assert str(caught.value) == f"invalid value for thing: {message}"


class TestForms:
    """``schema``, ``default_json`` and ``kind_of``: every form of an annotation follows what its conversion declares."""

    @pytest.mark.parametrize(
        "annotation, expected",
        [
            pytest.param(str, {"type": "string"}, id="str"),
            pytest.param(int, {"type": "integer"}, id="int"),
            pytest.param(float, {"type": "number"}, id="float"),
            pytest.param(bool, {"type": "boolean"}, id="bool"),
            pytest.param(Decimal, {"type": "number"}, id="decimal"),
            pytest.param(State, {"enum": ["draft", "open", "paid"], "type": "string"}, id="enum"),
            pytest.param(Level, {"enum": [1, 2]}, id="int-enum"),
            pytest.param(Literal["a", "b"], {"enum": ["a", "b"], "type": "string"}, id="str-literal"),
            pytest.param(Literal[1, 2], {"enum": [1, 2]}, id="int-literal"),
            pytest.param(Path, {"type": "string"}, id="path"),
            pytest.param(int | None, {"type": "integer"}, id="optional-int"),
            pytest.param(list[str], {"type": "array", "items": {"type": "string"}}, id="list-of-str"),
            pytest.param(list[int], {"type": "array", "items": {"type": "integer"}}, id="list-of-int"),
            pytest.param(
                list[State],
                {"type": "array", "items": {"enum": ["draft", "open", "paid"], "type": "string"}},
                id="list-of-enum",
            ),
            pytest.param(list[Path], {"type": "array", "items": {"type": "string"}}, id="list-of-path"),
            pytest.param(dict[str, int], {"type": "object"}, id="dict"),
            pytest.param(Money, {}, id="own-type"),
            pytest.param(Any, {}, id="any"),
        ],
    )
    def test_what_each_annotation_looks_like_to_an_agent(self, annotation: Any, expected: dict[str, Any]) -> None:
        assert schema(annotation) == expected

    def test_the_schema_of_a_type_of_your_own_follows_its_conversion(self) -> None:
        assert schema(Money) == {}
        money_conversion()
        assert schema(Money) == {"type": "string"}
        assert schema(Money | None) == {"type": "string"}
        assert schema(list[date]) == {"type": "array", "items": {"type": "string"}}

        @converter(Temperature, json="number")
        def temperature(raw: str) -> Temperature:
            return Temperature(float(raw))

        assert schema(Temperature) == {"type": "number"}

    @pytest.mark.parametrize(
        "annotation, value, expected",
        [
            pytest.param(str, "x", "x", id="str"),
            pytest.param(int, 3, 3, id="int"),
            pytest.param(float, 1.5, 1.5, id="float"),
            pytest.param(bool, True, True, id="bool"),
            pytest.param(Decimal, Decimal("2.50"), 2.5, id="decimal"),
            pytest.param(Decimal, Decimal(0), 0, id="whole-decimal"),
            pytest.param(State, State.open, "open", id="enum"),
            pytest.param(Level, Level.high, 2, id="int-enum"),
            pytest.param(Literal["a", "b"], "a", "a", id="literal"),
            pytest.param(str | None, None, None, id="optional"),
            pytest.param(Path, Path("a/b"), "a/b", id="path"),
            pytest.param(list[str], ["a", "b"], ["a", "b"], id="list-of-str"),
            pytest.param(list[int], [1, 2], [1, 2], id="list-of-int"),
            pytest.param(Money, Money("1"), "Money(amount='1')", id="own-type"),
        ],
    )
    def test_a_default_is_an_argument_of_its_type(self, annotation: Any, value: Any, expected: Any) -> None:
        assert default_json(annotation, value) == expected

    def test_the_default_of_a_type_of_your_own_is_what_its_conversion_takes(self) -> None:
        # With no conversion the default goes out as the object speaks of itself,
        # which for a type of your own is its ``repr`` -- not JSON, and a schema a
        # launcher cannot read. A conversion declaring ``json=`` is what fixes it.
        assert default_json(Money, Money("1.50")) == "Money(amount='1.50')"
        money_conversion()
        # ``json="string"`` sends ``str(value)``, so a conversion that means its
        # default to read back as the token has to be a type whose ``str`` is it.
        # ``Decimal`` and ``date`` are; a dataclass is not, and says so here.
        assert default_json(Money, Money("1.50")) == "Money(amount='1.50')"
        assert default_json(Temperature, Temperature(21.0)) == "Temperature(celsius=21.0)"

    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param(None, "null", id="null"),
            pytest.param(True, "boolean", id="boolean"),
            pytest.param(1, "integer", id="integer"),
            pytest.param(1.5, "number", id="number"),
            pytest.param("x", "string", id="string"),
            pytest.param([1], "array", id="array"),
            pytest.param({"a": 1}, "object", id="object"),
            pytest.param(Decimal("1"), None, id="decimal"),
            pytest.param(Money("1"), None, id="own-type"),
        ],
    )
    def test_the_json_kind_of_a_value(self, value: Any, expected: str | None) -> None:
        assert kind_of(value) == expected


class TestOwn:
    """A field's own ``Field(convert=...)`` comes before the converter, for a token and for a JSON string."""

    def test_it_converts_a_token_and_a_json_string(self) -> None:
        assert convert(int, "x", what="n", converter=str.upper) == "X"
        assert convert_json(int, "x", what="n", converter=str.upper) == "X"
        assert convert_json(list[int], ["a", "b"], what="n", converter=str.upper) == ["A", "B"]

    def test_a_json_value_that_is_not_a_string_is_refused(self) -> None:
        with pytest.raises(UsageError) as caught:
            convert_json(int, 1, what="n", converter=str.upper)
        assert str(caught.value) == "invalid value for n: expected a string"
        with pytest.raises(UsageError) as caught:
            convert_json(list[int], "x", what="n", converter=str.upper)
        assert str(caught.value) == "invalid value for n: expected a list"

    def test_a_refusal_is_a_usage_error_that_names_the_input(self) -> None:
        def refuse(raw: str) -> str:
            raise ValueError(f"{raw!r} is not ok")

        with pytest.raises(UsageError) as caught:
            convert(int, "no", what="n", converter=refuse)
        assert str(caught.value) == "invalid value for n: 'no' is not ok"


class TestProperties:
    """What holds of every value of a type, not only of the ones a table names."""

    @hypothesis.given(number=st.integers(min_value=-(2**63), max_value=(2**63) - 1))
    def test_every_integer_is_the_token_that_says_it(self, number: int) -> None:
        assert convert(int, str(number), what="--n") == number

    @hypothesis.given(text=st.text())
    def test_any_text_is_a_string_token(self, text: str) -> None:
        assert convert(str, text, what="--s") == text

    @hypothesis.given(day=st.dates())
    def test_every_date_is_the_token_that_says_it(self, day: date) -> None:
        assert convert(date, day.isoformat(), what="--day") == day

    @hypothesis.given(items=st.lists(st.text()))
    def test_a_list_of_strings_reads_back_from_its_json_form(self, items: list[str]) -> None:
        assert convert_json(list[str], default_json(list[str], items), what="thing") == items

    @hypothesis.given(text=st.text())
    def test_a_path_reads_back_from_its_json_form(self, text: str) -> None:
        path = PurePosixPath(text)
        assert convert_json(Path, default_json(Path, path), what="thing") == path

    @hypothesis.given(number=st.decimals(allow_nan=False, allow_infinity=False, places=2))
    def test_a_decimal_reads_back_from_its_json_form_as_the_number_it_is(self, number: Decimal) -> None:
        assert float(convert_json(Decimal, default_json(Decimal, number), what="thing")) == float(number)

    @hypothesis.given(value=JSON)
    def test_every_json_value_has_a_json_kind(self, value: Any) -> None:
        assert kind_of(value) in {"null", "boolean", "integer", "number", "string", "array", "object"}


#: What an example of the feature may name: a Python expression over the types of the tests.
NAMED = {
    "Decimal": Decimal,
    "date": date,
    "datetime": datetime,
    "time": time,
    "Level": Level,
    "Literal": Literal,
    "Money": Money,
    "Path": Path,
    "PurePosixPath": PurePosixPath,
    "State": State,
    "Temperature": Temperature,
}


def evaluate(text: str) -> Any:
    """What an example says: ``bool``, ``list[int]``, ``State.open`` or ``Decimal("1.50")``."""
    return evaluate_expression(text, NAMED)


@dataclass
class Converted:
    """What a conversion made of what it was given: the value, or the refusal."""

    value: Any = None
    refusal: UsageError | None = None


@given("a conversion of Temperature from a number")
def a_conversion_of_temperature() -> None:
    @converter(Temperature, json="number")
    def temperature(raw: str) -> Temperature:
        return Temperature(float(raw))


@when(parsers.parse('I convert the token "{token}" to {annotation}'), target_fixture="conversion")
def i_convert_the_token(token: str, annotation: str) -> Converted:
    try:
        return Converted(convert(evaluate(annotation), token, what="--thing"))
    except UsageError as refusal:
        return Converted(refusal=refusal)


@when(parsers.parse("I convert the JSON value {value} to {annotation}"), target_fixture="conversion")
def i_convert_the_json_value(value: str, annotation: str) -> Converted:
    try:
        return Converted(convert_json(evaluate(annotation), json.loads(value), what="thing"))
    except UsageError as refusal:
        return Converted(refusal=refusal)


@when(parsers.parse("I ask what {annotation} looks like to an agent"), target_fixture="form")
def i_ask_what_it_looks_like(annotation: str) -> dict[str, Any]:
    return schema(evaluate(annotation))


@then(parsers.parse("the value is {expected}"))
def the_value_is(conversion: Converted, expected: str) -> None:
    assert conversion.refusal is None, conversion.refusal
    wanted = evaluate(expected)
    assert conversion.value == wanted
    assert type(conversion.value) is type(wanted)


@then(parsers.parse('the refusal is "{message}"'))
def the_refusal_is(conversion: Converted, message: str) -> None:
    assert str(conversion.refusal) == message


@then(parsers.parse("the schema is {expected}"))
def the_schema_is(form: dict[str, Any], expected: str) -> None:
    assert form == json.loads(expected)
