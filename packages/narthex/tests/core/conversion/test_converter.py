"""The converter: which conversion an annotation gets, in what order they are asked, and how one of your own is declared.

Run from the project root::

    pytest
"""

from __future__ import annotations

import importlib
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal

import pytest

from narthex import UsageError
from narthex.core.conversion import Conversion, Converter, convert, convert_json, converter
from narthex.core.conversion.builtins import boolean, choice, decimal, enumeration, integer, path, real, text
from tests.core.conversion.support import (
    BUILTIN,
    Cents,
    Level,
    Money,
    State,
    Temperature,
    money_conversion,
    nothing,
    three,
)
from tests.support import ROOT, SRC

if TYPE_CHECKING:
    from collections.abc import Callable


class TestConversions:
    """The converter: which conversion an annotation gets, and in what order they are asked."""

    @pytest.mark.parametrize(
        "annotation, fn",
        [
            pytest.param(bool, boolean, id="bool"),
            pytest.param(State, enumeration, id="enum"),
            pytest.param(Level, enumeration, id="int-enum"),
            pytest.param(Literal["a"], choice, id="literal"),
            pytest.param(int, integer, id="int"),
            pytest.param(float, real, id="float"),
            pytest.param(Decimal, decimal, id="decimal"),
            pytest.param(str, text, id="str"),
            pytest.param(Path, path, id="path"),
            pytest.param(PurePosixPath, path, id="pure-path"),
        ],
    )
    def test_each_annotation_has_its_conversion(self, annotation: Any, fn: Callable[..., Any]) -> None:
        found = converter.conversion_for(annotation)
        assert found is not None
        assert found.fn is fn

    def test_an_annotation_no_conversion_is_registered_for_has_none(self) -> None:
        assert converter.conversion_for(Money) is None
        assert converter.conversion_for(int | str) is None

    def test_the_annotations_an_input_may_have_are_stripped_first(self) -> None:
        found = converter.conversion_for(int | None)
        assert found is not None
        assert found.fn is integer
        found = converter.conversion_for(State | None)
        assert found is not None
        assert found.fn is enumeration

    def test_it_holds_the_built_in_conversions_in_the_order_they_were_declared(self) -> None:
        assert [item.fn for item in converter.conversions] == list(BUILTIN)

    def test_a_converter_without_conversions_passes_everything_through(self) -> None:
        empty = Converter([])
        assert empty.conversions == ()
        assert empty.conversion_for(int) is None
        assert empty.convert(int, "12", what="n") == "12"
        assert empty.convert_json(int, 12, what="n") == 12
        assert empty.convert_json(bool, 1, what="n") == 1


class TestCustom:
    """A conversion of your own: declaring it with ``@converter(type)`` registers it with the converter."""

    def test_a_conversion_is_registered_by_being_declared(self) -> None:
        assert convert(Money, "1.50", what="--amount") == "1.50"
        money_from_token = money_conversion()
        found = converter.conversion_for(Money)
        assert found is not None
        assert found.fn is money_from_token
        assert convert(Money, "1.50", what="--amount") == Money("1.50")
        assert convert_json(Money, "1.50", what="amount") == Money("1.50")
        assert convert_json(list[Money], ["1.50"], what="amount") == [Money("1.50")]

    def test_a_refusal_of_your_own_is_a_usage_error_that_names_the_input(self) -> None:
        @converter(Money)
        def money(raw: str) -> Money:
            """``Money``: digits, a dot and digits, and nothing else."""
            whole, _, fraction = raw.partition(".")
            if not (whole.isdigit() and fraction.isdigit() and len(fraction) == 2):
                raise ValueError(f"{raw!r} is not an amount")
            return Money(raw)

        with pytest.raises(UsageError) as caught:
            convert(Money, "soon", what="--amount")
        assert str(caught.value) == "invalid value for --amount: 'soon' is not an amount"
        with pytest.raises(UsageError) as caught:
            convert_json(Money, 150, what="amount")
        assert str(caught.value) == "invalid value for amount: expected a string"

    def test_a_conversion_is_for_a_type_its_subclasses_and_its_subscripts(self) -> None:
        @converter(Money)
        def money(annotation: Any, raw: str) -> Any:
            return annotation(raw)

        @converter(list)
        def listed(annotation: Any, raw: str) -> Any:
            return annotation(raw.split(","))

        assert isinstance(convert(Cents, "5", what="n"), Cents)
        assert convert(Money, "5", what="n") == Money("5")
        assert convert(list[str], "a,b", what="n") == ["a", "b"]
        assert convert(list, "a,b", what="n") == ["a", "b"]

    def test_a_converter_registers_every_conversion_of_the_framework(self) -> None:
        money_from_token = money_conversion()
        own = Converter()
        assert [item.fn for item in own.conversions] == [*BUILTIN, money_from_token]
        assert own.convert(Money, "1.50", what="--amount") == Money("1.50")
        assert own.convert_json(Money, "1.50", what="amount") == Money("1.50")

    def test_a_conversion_declared_first_is_asked_before_the_built_in_ones(self) -> None:
        @converter(str, first=True)
        def shout(raw: str) -> str:
            return raw.upper()

        assert converter.conversions[0].fn is shout
        assert convert(str, "x", what="n") == "X"
        assert convert_json(str, "x", what="n") == "X"
        # A converter created later asks them in the same order as the one of the framework.
        assert [item.fn for item in Converter().conversions] == [item.fn for item in converter.conversions]

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(True, id="true"),
            pytest.param([], id="list"),
            pytest.param(None, id="null"),
        ],
    )
    def test_a_conversion_says_what_json_kind_it_takes(self, value: Any) -> None:
        @converter(Temperature, json="number")
        def temperature(raw: str) -> Temperature:
            return Temperature(float(raw))

        assert convert_json(Temperature, 21, what="t") == Temperature(21.0)
        assert convert_json(Temperature, 21.5, what="t") == Temperature(21.5)
        assert convert_json(Temperature, "21", what="t") == Temperature(21.0)
        assert convert(Temperature, "21", what="t") == Temperature(21.0)
        with pytest.raises(UsageError) as caught:
            convert_json(Temperature, value, what="t")
        assert str(caught.value) == "invalid value for t: expected a number"

    def test_a_conversion_with_optional_parameters_is_given_the_token_alone(self) -> None:
        @converter(Temperature)
        def temperature(raw: str, unit: str = "C") -> Temperature:
            return Temperature(float(raw))

        found = converter.conversion_for(Temperature)
        assert found is not None
        assert found.arity == 1
        assert convert(Temperature, "21", what="t") == Temperature(21.0)

    @pytest.mark.parametrize("fn", [pytest.param(nothing, id="nothing"), pytest.param(three, id="three")])
    def test_a_conversion_must_take_the_token(self, fn: Callable[..., Any]) -> None:
        with pytest.raises(TypeError) as caught:
            converter(Money)(fn)
        assert str(caught.value) == f"{fn.__name__} is not a conversion: it takes the token, or the annotation and the token"
        assert converter.conversion_for(Money) is None

    def test_a_conversion_is_registered_for_a_type(self) -> None:
        def bare(raw: str) -> Money:
            return Money(raw)

        with pytest.raises(TypeError) as caught:
            converter()
        assert str(caught.value) == "a conversion is registered for a type: @converter(type)"
        with pytest.raises(TypeError) as caught:
            converter(bare)  # @converter without a type
        assert str(caught.value) == "a conversion is registered for a type: @converter(type)"
        with pytest.raises(TypeError) as caught:
            converter(Money, json="money")(bare)
        assert str(caught.value) == "bare: json must be one of boolean, integer, number, string, enum, not 'money'"
        assert converter.conversion_for(Money) is None

    def test_a_conversion_can_be_unregistered_by_function_and_by_type(self) -> None:
        @converter(Money)
        def one(raw: str) -> Money:
            return Money(raw)

        @converter(Money)
        def two(raw: str) -> Money:
            return Money(raw)

        found = converter.conversion_for(Money)
        assert found is not None
        assert found.fn is one  # of two conversions for a type, the one registered first is asked
        converter.unregister(one)
        found = converter.conversion_for(Money)
        assert found is not None
        assert found.fn is two
        converter.unregister(one)  # not registered any more: not an error
        found = converter.conversion_for(Money)
        assert found is not None
        assert found.fn is two
        converter.unregister(Money)
        assert converter.conversion_for(Money) is None
        assert convert(Money, "1.50", what="n") == "1.50"

    def test_an_application_converters_module_registers_before_the_native_run(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The conventional module is imported explicitly, not discovered by filename."""
        package = tmp_path / "converter_sample"
        package.mkdir()
        (package / "__init__.py").write_text("", encoding="utf-8")
        (package / "types.py").write_text(
            "from dataclasses import dataclass\n\n@dataclass\nclass Token:\n    value: str\n",
            encoding="utf-8",
        )
        (package / "converters.py").write_text(
            "from narthex import converter\nfrom .types import Token\n\n@converter(Token)\ndef token(raw: str) -> Token:\n    return Token(raw)\n",
            encoding="utf-8",
        )
        (package / "app.py").write_text(
            "from narthex import App, Argument\n"
            "from . import converters  # noqa: F401\n"
            "from .types import Token\n\n"
            "app = App('sample')\n\n"
            "@app.cmd\n"
            "def show(value: Token = Argument()) -> str:\n"
            "    return type(value).__name__\n",
            encoding="utf-8",
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        try:
            module: Any = importlib.import_module("converter_sample.app")
            code, records = module.app.invoke(["show", "abc"])
            assert (code, records) == (0, ["Token"]), (code, records)
        finally:
            converters_module: Any = sys.modules.get("converter_sample.converters")
            if converters_module is not None:
                converter.unregister(converters_module.token)
            for name in tuple(sys.modules):
                if name == "converter_sample" or name.startswith("converter_sample."):
                    del sys.modules[name]

    def test_a_converter_can_be_given_exactly_its_conversions(self) -> None:
        only = Converter([Conversion(bool, boolean, "boolean")])
        assert [item.fn for item in only.conversions] == [boolean]
        assert only.convert(bool, "yes", what="n") is True
        assert only.convert(int, "12", what="n") == "12"
        only.unregister(only.conversions[0])
        assert only.conversions == ()

    def test_a_conversion_of_another_converter_is_not_registered_with_the_framework(self) -> None:
        own = Converter([])

        @own(int)
        def double(raw: str) -> int:
            return int(raw) * 2

        assert own.convert(int, "3", what="n") == 6
        assert convert(int, "3", what="n") == 3
        assert double not in [item.fn for item in converter.conversions]
        assert double not in [item.fn for item in Converter().conversions]

    def test_importing_the_conversions_before_the_converter_registers_them_all(self) -> None:
        code = (
            "from narthex.core.conversion.builtins import text\n"
            "from narthex.core.conversion.converter import converter\n"
            "names = [item.fn.__name__ for item in converter.conversions]\n"
            "expected = [\n"
            "    'secret_conversion', 'boolean', 'enumeration', 'choice', 'integer', 'real',\n"
            "    'decimal', 'text', 'path', 'datetime_from_token', 'date_from_token', 'time_from_token',\n"
            "]\n"
            "assert names == expected, names\n"
        )
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        command = [sys.executable, "-c", code]
        options = {"cwd": ROOT, "env": env, "capture_output": True, "text": True, "check": False, "shell": False}
        done = subprocess.run(command, **options)  # noqa: S603
        assert (done.returncode, done.stderr) == (0, "")
