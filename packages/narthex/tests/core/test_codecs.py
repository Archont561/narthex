"""Codecs: the text, JSON and config-file form of a value, the built-in ones and your own.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import IntEnum, StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple
from uuid import UUID

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, AppContext, OutputError, codec
from narthex.core.codecs import NoCodec, mapping_json
from narthex.core.conversion import convert
from narthex.output.shapes import inline, scalar
from tests.expressions import evaluate_expression
from tests.support import JSON

scenarios("core/codecs.feature")

#: The name of a setting in a config file: a bare key.
KEY = st.from_regex(r"[A-Za-z0-9_-]{1,12}", fullmatch=True)
#: What a config file reads back as it was written.
PLAIN = st.booleans() | st.integers(min_value=-(2**63), max_value=2**63 - 1) | st.floats(allow_nan=False, allow_infinity=False) | st.text()
#: What the text form of a value is a token for.
SCALAR = (
    st.text() | st.integers(min_value=-(2**63), max_value=2**63 - 1) | st.booleans() | st.decimals(allow_nan=False, allow_infinity=False, places=2)
)
#: What a config file holds as the token its conversion takes.
TOKEN = st.decimals(min_value=Decimal("-1e6"), max_value=Decimal("1e6"), places=2) | st.text().map(PurePosixPath)


def lines(table: dict[str, Any]) -> str:
    """A config file that holds ``table``: one ``name = value`` line per entry, the way settings are written."""
    return "".join(f"{name} = {codec.toml_of(value)}\n" for name, value in table.items())


THE_UUID = UUID("12345678-1234-5678-1234-567812345678")


class Mode(StrEnum):
    """An enumeration of strings."""

    dev = "dev"
    prod = "prod"


class Level(IntEnum):
    """An enumeration of integers."""

    low = 1
    high = 2


@dataclass
class Money:
    """A type no codec is registered for: a record in text, a dataclass in JSON."""

    amount: Decimal


class Ctx(AppContext[Any]):
    """The context of the throwaway app below."""


class TestBuiltIn:
    """What each family of values looks like as text, as JSON and in a config file."""

    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param(None, "null", id="null"),
            pytest.param(True, "true", id="true"),
            pytest.param(False, "false", id="false"),
            pytest.param(Mode.dev, "dev", id="str-enum"),
            pytest.param(Level.low, "1", id="int-enum"),
            pytest.param(3, "3", id="int"),
            pytest.param(1.5, "1.5", id="float"),
            pytest.param(Decimal("1.50"), "1.50", id="decimal"),
            pytest.param("x", "x", id="str"),
            pytest.param(date(2026, 12, 5), "2026-12-05", id="date"),
            pytest.param(Path("a/b"), "a/b", id="path"),
            pytest.param(PurePosixPath("a/b"), "a/b", id="pure-path"),
            pytest.param(THE_UUID, str(THE_UUID), id="uuid"),
            pytest.param(b"hi", "hi", id="bytes"),
            pytest.param(b"h\xffi", "h\ufffdi", id="undecodable-bytes"),
            pytest.param([1, 2], None, id="list"),
            pytest.param({"a": 1}, None, id="dict"),
            pytest.param(Money(Decimal("1.50")), None, id="record"),
            pytest.param(object(), None, id="object"),
        ],
    )
    def test_the_text_form_of_a_value(self, value: Any, expected: str | None) -> None:
        assert scalar(value) == expected

    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param(None, None, id="null"),
            pytest.param(True, True, id="true"),
            pytest.param(False, False, id="false"),
            pytest.param(Mode.dev, "dev", id="str-enum"),
            pytest.param(Level.low, 1, id="int-enum"),
            pytest.param(3, 3, id="int"),
            pytest.param(1.5, 1.5, id="float"),
            pytest.param(Decimal("1.50"), "1.50", id="decimal"),
            pytest.param("x", "x", id="str"),
            pytest.param(date(2026, 12, 5), "2026-12-05", id="date"),
            pytest.param(Path("a/b"), "a/b", id="path"),
            pytest.param(THE_UUID, str(THE_UUID), id="uuid"),
            pytest.param([1, Decimal("1.50")], [1, "1.50"], id="list"),
            pytest.param({"a": Level.high}, {"a": 2}, id="dict"),
            pytest.param(Money(Decimal("1.50")), {"amount": "1.50"}, id="record"),
        ],
    )
    def test_the_json_form_of_a_value(self, value: Any, expected: Any) -> None:
        assert codec.json_of(value) == expected

    def test_a_value_json_has_no_form_for_is_an_error(self) -> None:
        with pytest.raises(OutputError) as caught:
            codec.json_of(float("nan"))
        assert str(caught.value) == "cannot encode nan at $: JSON has no such number"
        with pytest.raises(OutputError) as caught:
            codec.json_of([float("inf")])
        assert str(caught.value) == "cannot encode inf at $[0]: JSON has no such number"
        with pytest.raises(OutputError) as caught:
            codec.json_of(b"hi")
        assert str(caught.value) == "cannot encode bytes at $: no JSON codec is registered for bytes"
        assert caught.value.hint == "register one with @codec.json(bytes)"

    @pytest.mark.parametrize(
        "value, expected",
        [
            pytest.param(True, "true", id="true"),
            pytest.param(False, "false", id="false"),
            pytest.param(Mode.dev, '"dev"', id="str-enum"),
            pytest.param(Level.low, "1", id="int-enum"),
            pytest.param(3, "3", id="int"),
            pytest.param(1.5, "1.5", id="float"),
            pytest.param(Decimal("1.50"), "1.50", id="decimal"),
            pytest.param(Decimal("3"), "3", id="whole-decimal"),
            pytest.param("x", '"x"', id="str"),
            pytest.param('a "quoted" \\ line', '"a \\"quoted\\" \\\\ line"', id="quoted-str"),
            pytest.param(date(2026, 12, 5), '"2026-12-05"', id="date"),
            pytest.param(Path("a/b"), '"a/b"', id="path"),
            pytest.param(THE_UUID, f'"{THE_UUID}"', id="uuid"),
            pytest.param(None, None, id="null"),
            pytest.param(b"hi", None, id="bytes"),
            pytest.param(Money(Decimal("1.50")), None, id="record"),
        ],
    )
    def test_the_config_file_form_of_a_value(self, value: Any, expected: str | None) -> None:
        assert codec.toml_of(value) == expected

    def test_a_boolean_is_not_the_number_it_equals_and_an_enumeration_is_not_its_base(self) -> None:
        assert scalar(True) == "true"
        assert codec.json_of(True) is True
        assert scalar(Mode.dev) == "dev"
        assert scalar(Level.low) == "1"
        assert codec.toml_of(Level.low) == "1"
        assert inline(Mode.prod) == "prod"

    def test_a_value_no_json_codec_is_registered_for_has_none(self) -> None:
        with pytest.raises(NoCodec):
            codec.json_of(object())
        with pytest.raises(NoCodec) as caught:
            codec.json_of({"a": [object()]})
        assert str(caught.value) == "cannot encode object at $.a[0]: no JSON codec is registered for object"
        assert (caught.value.name, caught.value.path) == ("object", "$.a[0]")


class TestYourOwn:
    """A codec of your own: declaring it with ``@codec(type)`` registers it with the codecs."""

    def test_a_type_may_have_a_text_form_and_a_json_form(self) -> None:
        @codec(Money)
        def money_text(value: Money) -> str:
            return f"${value.amount}"

        @codec.json(Money)
        def money_json(value: Money) -> Any:
            return float(value.amount)

        money = Money(Decimal("1.50"))
        assert scalar(money) == "$1.50"
        assert inline(money) == "$1.50"
        assert codec.json_of(money) == 1.5
        assert codec.json_of([money]) == [1.5]
        assert codec.toml_of(money) is None

    def test_one_form_without_the_other(self) -> None:
        @codec.json(Money)
        def money_json(value: Money) -> Any:
            return str(value.amount)

        money = Money(Decimal("1.50"))
        assert codec.json_of(money) == "1.50"
        assert scalar(money) is None
        assert inline(money) == "amount=1.50"

    def test_one_registration_covers_text_and_json_output(self) -> None:
        @codec(Money)
        def money_text(value: Money) -> str:
            return f"${value.amount}"

        @codec.json(Money)
        def money_json(value: Money) -> Any:
            return str(value.amount)

        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def price(ctx: Ctx) -> Money:
            """The price."""
            return Money(Decimal("1.50"))

        out, err = io.StringIO(), io.StringIO()
        code, records = app.invoke(["price"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=".")
        assert (code, out.getvalue()) == (0, "$1.50\n")
        assert records == [Money(Decimal("1.50"))]
        out = io.StringIO()
        code, _ = app.invoke(["--json", "price"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=".")
        assert (code, out.getvalue()) == (0, '"1.50"\n')

    def test_a_codec_is_for_a_type_its_subclasses_and_nothing_else(self) -> None:
        @codec(Money)
        def money_text(value: Money) -> str:
            return f"${value.amount}"

        @dataclass
        class Cents(Money):
            """A member of a family of types."""

        assert scalar(Cents(Decimal("0.50"))) == "$0.50"
        assert scalar(Decimal("0.50")) == "0.50"
        assert scalar(object()) is None

    def test_a_codec_can_be_unregistered_by_function_and_by_type(self) -> None:
        @codec(Money)
        def one(value: Money) -> str:
            return "one"

        @codec(Money)
        def two(value: Money) -> str:
            return "two"

        assert scalar(Money(Decimal("1"))) == "one"  # of two codecs for a type, the first is asked
        codec.unregister(one)
        assert scalar(Money(Decimal("1"))) == "two"
        codec.unregister(one)  # not registered any more: not an error
        assert scalar(Money(Decimal("1"))) == "two"
        codec.unregister(Money)
        assert scalar(Money(Decimal("1"))) is None

    def test_a_codec_is_registered_for_a_type(self) -> None:
        def money_text(value: Money) -> str:
            return f"${value.amount}"

        with pytest.raises(TypeError) as caught:
            codec()
        assert str(caught.value) == "a codec is registered for a type: @codec(type)"
        with pytest.raises(TypeError) as caught:
            codec(money_text)  # @codec without a type
        assert str(caught.value) == "a codec is registered for a type: @codec(type)"
        assert scalar(Money(Decimal("1"))) is None

    def test_a_codec_must_take_what_it_is_given(self) -> None:
        def nothing() -> str:
            return ""

        def two(value: Money, path: str) -> str:
            return ""

        def four(value: Money, path: str, encode: Any, extra: Any) -> Any:
            return None

        with pytest.raises(TypeError) as caught:
            codec(Money)(nothing)
        assert str(caught.value) == "nothing is not a text codec: it takes the value"
        with pytest.raises(TypeError) as caught:
            codec(Money)(two)
        assert str(caught.value) == "two is not a text codec: it takes the value"
        with pytest.raises(TypeError) as caught:
            codec.json(Money)(four)
        assert str(caught.value) == "four is not a json codec: it takes the value, and may take where it is and the encoder"
        assert scalar(Money(Decimal("1"))) is None

    def test_a_json_codec_may_take_where_the_value_is_and_the_encoder(self) -> None:
        @codec.json(Money)
        def money_json(value: Money, path: str, encode: Any) -> Any:
            return {"at": path, "amount": encode(value.amount, path)}

        assert codec.json_of(Money(Decimal("1.50"))) == {"at": "$", "amount": "1.50"}

    def test_the_built_in_codecs_are_asked_in_the_order_they_were_declared(self) -> None:
        assert [item.fn.__name__ for item in codec.registered("text")] == (
            [
                "null_text",
                "bool_text",
                "enum_text",
                "number_text",
                "str_text",
                "moment_text",
                "name_text",
                "bytes_text",
                "secret_text",
            ]
        )
        assert [item.fn.__name__ for item in codec.registered("json")] == (
            [
                "null_json",
                "bool_json",
                "enum_json",
                "int_json",
                "real_json",
                "decimal_json",
                "str_json",
                "moment_json",
                "name_json",
                "secret_json",
            ]
        )
        assert [item.fn.__name__ for item in codec.defaults("json")] == [
            "dataclass_json",
            "mapping_json",
            "namedtuple_json",
            "sequence_json",
            "method_json",
            "pydantic_json",
        ]
        assert codec.defaults("text") == codec.defaults("toml") == ()


class TestDefaults:
    """What a value is written as when no codec is declared for it: the default codecs, which every declared codec comes before."""

    def test_a_dataclass_is_an_object_of_its_fields(self) -> None:
        @dataclass
        class Line:
            """One line of an order."""

            item: str
            count: int

        assert codec.json_of(Line("a", 2)) == {"item": "a", "count": 2}
        assert codec.json_of([Line("a", 2)]) == [{"item": "a", "count": 2}]
        with pytest.raises(NoCodec):
            codec.json_of(Line)  # the class itself is no instance of it

    def test_a_mapping_is_an_object_whose_keys_are_text(self) -> None:
        assert codec.json_of({1: "a", "b": 2}) == {"1": "a", "b": 2}
        with pytest.raises(OutputError) as caught:
            codec.json_of({(1, 2): "a"})
        assert str(caught.value) == "cannot encode a tuple key at $"

    def test_a_sequence_is_an_array(self) -> None:
        assert codec.json_of((1, [2, {3}])) == [1, [2, [3]]]
        assert codec.json_of(frozenset({1})) == [1]

    def test_a_namedtuple_is_an_object_of_its_fields(self) -> None:
        class Line(NamedTuple):
            item: str
            count: int = 1

        assert codec.json_of(Line("a")) == {"item": "a", "count": 1}
        assert codec.json_of([Line("b", 2)]) == [{"item": "b", "count": 2}]
        with pytest.raises(NoCodec) as caught:
            codec.json_of(Line("c", object()))
        assert caught.value.path == "$.count"

    def test_an_object_with_a_json_method_is_what_the_method_returns(self) -> None:
        class Stamp:
            """An object that says what it is as JSON."""

            def __json__(self) -> dict[str, Any]:
                return {"at": date(2026, 12, 5)}

        assert codec.json_of(Stamp()) == {"at": "2026-12-05"}

    def test_a_pydantic_model_is_what_model_dump_returns(self) -> None:
        class Model:
            """What a pydantic model looks like to the registry: a ``model_dump`` that takes a mode."""

            def model_dump(self, **mode: Any) -> dict[str, Any]:
                return {"mode": mode, "amount": Decimal("1.50")}

        class Older:
            """A model whose ``model_dump`` takes nothing."""

            def model_dump(self) -> dict[str, Any]:
                return {"ok": True}

        assert codec.json_of(Model()) == {"mode": {"mode": "json"}, "amount": "1.50"}
        assert codec.json_of(Older()) == {"ok": True}

    def test_a_declared_codec_comes_before_the_default_of_its_family(self) -> None:
        @codec.json(dict)
        def dict_json(value: dict[str, Any]) -> Any:
            return sorted(value)

        assert codec.json_of({"b": 1, "a": 2}) == ["a", "b"]
        assert codec.json_of([{"b": 1, "a": 2}]) == [["a", "b"]]

        @codec.json(Money)
        def money_json(value: Money, path: str, encode: Any) -> Any:
            return {"at": path, "amount": encode(value.amount, path)}

        assert codec.json_of([Money(Decimal("1.50"))]) == [{"at": "$[0]", "amount": "1.50"}]

    def test_a_default_is_not_removed_by_unregistering_what_it_is_for(self) -> None:
        codec.unregister(Mapping)
        codec.unregister(mapping_json)
        assert codec.json_of({"a": 1}) == {"a": 1}


class TestProperties:
    """What holds of every value of a type, not only of the ones a table names."""

    @hypothesis.given(value=JSON)
    def test_what_json_already_is_is_encoded_as_itself(self, value: Any) -> None:
        assert codec.json_of(value) == value

    @hypothesis.given(value=SCALAR)
    def test_the_text_of_a_value_is_the_token_that_converts_back_to_it(self, value: Any) -> None:
        text = codec.text_of(value)
        assert text is not None
        assert convert(type(value), text, what="--thing") == value

    @hypothesis.given(table=st.dictionaries(KEY, PLAIN))
    def test_a_table_of_scalars_reads_back_from_a_config_file_as_it_was_written(self, table: dict[str, Any]) -> None:
        assert tomllib.loads(lines(table)) == table

    @hypothesis.given(table=st.dictionaries(KEY, TOKEN))
    def test_what_a_config_file_holds_of_a_value_is_the_token_its_conversion_takes(self, table: dict[str, Any]) -> None:
        held = tomllib.loads(lines(table))
        assert {name: convert(type(value), str(held[name]), what=name) for name, value in table.items()} == table


#: What an example of the feature may name: a Python expression over the types of the tests.
NAMED = {"Decimal": Decimal, "Level": Level, "Mode": Mode, "Money": Money}


def evaluate(text: str) -> Any:
    """What an example says: ``True``, ``Mode.dev``, ``Money(Decimal("1.50"))`` or ``float("nan")``."""
    return evaluate_expression(text, NAMED)


@dataclass
class Written:
    """What a value was written as: its text, its JSON or its config-file form, or the refusal."""

    text: str | None = None
    json: Any = None
    toml: str | None = None
    refusal: OutputError | None = None


@given("a text codec and a JSON codec for Money")
def a_text_codec_and_a_json_codec_for_money() -> None:
    @codec(Money)
    def money_text(value: Money) -> str:
        return f"${value.amount}"

    @codec.json(Money)
    def money_json(value: Money) -> Any:
        return float(value.amount)


@when(parsers.parse("I write {value} as text"), target_fixture="written")
def i_write_as_text(value: str) -> Written:
    return Written(text=scalar(evaluate(value)))


@when(parsers.parse("I write {value} as JSON"), target_fixture="written")
def i_write_as_json(value: str) -> Written:
    try:
        return Written(json=codec.json_of(evaluate(value)))
    except OutputError as refusal:
        return Written(refusal=refusal)


@when(parsers.parse("I write {value} in a config file"), target_fixture="written")
def i_write_in_a_config_file(value: str) -> Written:
    return Written(toml=codec.toml_of(evaluate(value)))


@then(parsers.parse('the text is "{text}"'))
def the_text_is(written: Written, text: str) -> None:
    assert written.text == text


@then(parsers.parse("the JSON is {expected}"))
def the_json_is(written: Written, expected: str) -> None:
    assert written.json == json.loads(expected)


@then(parsers.parse("the config file has {toml}"))
def the_config_file_has(written: Written, toml: str) -> None:
    assert written.toml == toml


@then(parsers.parse('the refusal is "{message}"'))
def the_refusal_is(written: Written, message: str) -> None:
    assert str(written.refusal) == message
