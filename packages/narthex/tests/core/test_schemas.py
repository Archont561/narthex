"""``$defs``: the shape of every model a command returns, checked against JSON Schema.

This is TASK-51. The manifest says a command returns ``Invoice``; these tests are about
whether what it says about ``Invoice`` is true, and whether a consumer can rely on it.

Four things are checked, and they fail in different ways:

- **It is JSON Schema.** Every definition is validated as a schema by the reference
  implementation (``jsonschema``), not by the code that wrote it. A writer checking its
  own output proves nothing.
- **Every family.** Dataclass, TypedDict, NamedTuple, pydantic, Enum and a plain object
  each describe themselves, and a model nested in another model is reached.
- **No dangling ``$ref``.** A reference into ``$defs`` that is not there is valid JSON
  Schema until something follows it, which is why the check walks the table instead of
  trusting that it looks right.
- **A payload validates.** A real instance of the model passes its definition, and an
  instance missing a required field is rejected. This is the criterion the whole task
  exists for: a generator that emits a type from this table is promising that a real
  payload matches it.

Run from the project root::

    pytest
"""

from __future__ import annotations

import enum
import importlib.util
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple, TypedDict

import jsonschema
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, codec
from narthex.core import schemas
from tests.core.declarations.support import Ctx

scenarios("core/schemas.feature")


class Colour(enum.Enum):
    """An enum: its members are values, not fields."""

    RED = "red"
    BLUE = "blue"


class Address(TypedDict):
    """A TypedDict: ``total=False`` decides requiredness key by key."""

    street: str


class Sku(NamedTuple):
    """A NamedTuple with a default, so one field is required and one is not."""

    code: str
    quantity: int = 1


class Customer(TypedDict, total=False):
    """Every key optional."""

    name: str


@dataclass
class Shipping:
    """A dataclass, so defaults decide requiredness."""

    address: Address
    days: int = 2


if importlib.util.find_spec("pydantic") is not None:
    import pydantic

    class Item(pydantic.BaseModel):
        """A v2 model: ``model_fields`` decides what is required."""

        name: str
        tags: list[str] = []

    @dataclass
    class Wrapper:
        """A dataclass whose one field is a pydantic model."""

        item: Item

    @dataclass
    class Receipt:
        """One table that reaches all five families: what the golden records.

        ``Order`` reaches four of them and ``Wrapper`` the fifth; a consumer reads
        one table, so the golden is one table -- dataclass, NamedTuple, enum,
        TypedDict and pydantic in a single ``$defs`` a client generator would be
        handed.
        """

        number: int
        sku: Sku
        colour: Colour
        shipping: Shipping
        customer: Customer
        item: Item


@dataclass
class Tree:
    """A model that contains itself through a field, which is where a real cycle hides."""

    children: list[Tree]


@dataclass
class Basket:
    """A dataclass whose field is another model: the shortest table with a reference in it."""

    shipping: Shipping


@dataclass
class Order:
    """A model that reaches four of the other families, one of them twice."""

    number: int
    sku: Sku
    colour: Colour
    shipping: Shipping
    customer: Customer | None = None


class Plain:
    """A class that is none of the named families: described from its own annotations."""

    order_id: int
    note: str | None


def document_of(returned: Any) -> dict[str, Any]:
    """The document of a one-command app whose command returns the class ``returned`` names.

    The annotation has to be written where an app is written -- in a function's
    signature -- for the reflection to see it at all, so this is built from the
    class at call time rather than as a decorator over a fixed function.
    """
    app: App[Ctx] = App("shop", ctx=Ctx)

    def show() -> Any:
        """Show one."""
        return None

    show.__annotations__["return"] = returned
    app.cmd(show)
    return app.document()


def name_of(cls: type) -> str:
    """The key a definition of ``cls`` has: its import path, which is its own module's, not this file's."""
    return f"{cls.__module__}.{cls.__qualname__}"


def defs_of(annotation: Any) -> dict[str, Any]:
    """The ``$defs`` table the document writes for ``annotation``."""
    defs: dict[str, Any] = {}
    schemas.schema_of(annotation, defs=defs)
    return defs


class TestTheDefinitionsAreSchemas:
    """AC#1: they are JSON Schema, checked by something other than this package."""

    @pytest.mark.parametrize("annotation", [Shipping, Sku, Address, Colour, Plain, Order])
    def test_every_definition_validates_as_a_schema(self, annotation: Any) -> None:
        for name, body in defs_of(annotation).items():
            jsonschema.Draft202012Validator.check_schema(body)
            assert body["x-narthex-model"] in schemas.MODEL_KINDS, name

    def test_the_table_is_in_the_manifest(self) -> None:
        document = document_of(Order)
        assert name_of(Order) in document["$defs"]
        # and the app that returns a primitive has none at all
        assert "$defs" not in document_of(str)


class TestEveryFamily:
    """AC#2: all of them are described, and one nested in another is reached."""

    def test_a_dataclass(self) -> None:
        body = defs_of(Shipping)[name_of(Shipping)]
        assert body["x-narthex-model"] == "dataclass"
        assert body["properties"]["days"] == {"type": "integer"}
        assert body["required"] == ["address"]  # `days` has a default

    def test_a_typeddict(self) -> None:
        body = defs_of(Address)[name_of(Address)]
        assert body["x-narthex-model"] == "typeddict"
        assert body["required"] == ["street"]

    def test_a_typeddict_that_is_entirely_optional(self) -> None:
        body = defs_of(Customer)[name_of(Customer)]
        assert body["properties"] == {"name": {"type": "string"}}
        assert "required" not in body

    def test_a_namedtuple(self) -> None:
        body = defs_of(Sku)[name_of(Sku)]
        assert body["x-narthex-model"] == "namedtuple"
        assert body["required"] == ["code"]  # `quantity` has a default

    def test_an_enum(self) -> None:
        body = defs_of(Colour)[name_of(Colour)]
        assert body == {"enum": ["red", "blue"], "x-narthex-model": "enum"}

    def test_a_plain_object(self) -> None:
        body = defs_of(Plain)[name_of(Plain)]
        assert body["x-narthex-model"] == "plain"
        assert sorted(body["properties"]) == ["note", "order_id"]

    def test_a_pydantic_model(self) -> None:
        pydantic = pytest.importorskip("pydantic")
        if not pydantic.VERSION.startswith("2."):
            pytest.skip(f"a pydantic {pydantic.VERSION} model is not a v2 model")

        class Item(pydantic.BaseModel):
            name: str
            tags: list[str] = []

        body = defs_of(Item)[name_of(Item)]
        assert body["x-narthex-model"] == "pydantic"
        assert body["required"] == ["name"]

    def test_a_pydantic_model_nested_in_a_dataclass(self) -> None:
        """The nesting is the point: a v2 model reached from a dataclass field, described by both."""
        pydantic = pytest.importorskip("pydantic")
        if not pydantic.VERSION.startswith("2."):
            pytest.skip(f"a pydantic {pydantic.VERSION} model is not a v2 model")

        defs: dict[str, Any] = {}
        schemas.schema_of(Wrapper, defs=defs)
        assert defs[name_of(Wrapper)]["properties"]["item"] == {"$ref": f"#/$defs/{name_of(Item)}"}
        assert defs[name_of(Item)] == {
            "type": "object",
            "properties": {"name": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}},
            "required": ["name"],
            "x-narthex-model": "pydantic",
        }

    def test_a_model_reached_four_ways_is_described_once(self) -> None:
        defs = defs_of(Order)
        assert sorted(name.rsplit(".", 1)[-1] for name in defs) == ["Address", "Colour", "Customer", "Order", "Shipping", "Sku"]
        assert all(name.startswith(f"{__name__}.") or "<locals>" in name for name in defs)

    def test_a_recursive_model_is_refused_rather_than_walked(self) -> None:
        """A cycle is refused by name; the alternative is a table with a `$ref` cycle in it.

        The cycle is inside a field, which is where a real one hides: checking the
        return's own annotation would miss `Tree.children` pointing back at `Tree`.
        """
        defs: dict[str, Any] = {}
        with pytest.raises(schemas.Unresolvable, match="recursive"):
            schemas.schema_of(Tree, defs=defs)


class TestNoReferenceDangles:
    """AC#3: every ``$ref`` resolves inside the same document."""

    @pytest.mark.parametrize("annotation", [Order, Shipping, Basket])
    def test_each_reference_names_a_definition_in_the_table(self, annotation: Any) -> None:
        document = document_of(annotation)
        defs = document["$defs"]
        found: list[str] = []

        def walk(value: Any) -> None:
            if isinstance(value, dict):
                ref = value.get("$ref")
                if isinstance(ref, str):
                    found.append(ref)
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)

        walk(defs)
        assert found, "the fixture should reach at least one definition by reference"
        for ref in found:
            assert ref.startswith("#/$defs/")
            assert ref.removeprefix("#/$defs/") in defs, f"{ref} is not in the table"


class TestARealPayload:
    """AC#4: what the table promises is what the model produces, and a wrong payload is refused."""

    def test_a_real_order_validates(self) -> None:
        created = Order(number=1, sku=Sku("a"), colour=Colour.RED, shipping=Shipping(Address(street="x")))
        jsonschema.validate(codec.json_of(created), _self_contained(Order))

    def test_a_payload_missing_a_required_field_is_rejected(self) -> None:
        created = Order(number=1, sku=Sku("a"), colour=Colour.RED, shipping=Shipping(Address(street="x")))
        payload = codec.json_of(created)
        del payload["number"]
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(payload, _self_contained(Order))

    def test_a_field_of_the_wrong_type_is_rejected(self) -> None:
        created = Order(number=1, sku=Sku("a"), colour=Colour.RED, shipping=Shipping(Address(street="x")))
        payload = codec.json_of(created)
        payload["number"] = "one"
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(payload, _self_contained(Order))


class TestTheTableIsTheGolden:
    """TASK-63 AC#1: the ``$defs`` table for all five families, recorded byte for byte.

    The table is what a consumer reads: a client generator types a method from it,
    a language server completes from it. A unit test that asserts three fields
    cannot notice that a fourth became optional, so the golden is the whole answer
    -- a diff in ``tests/golden/defs`` is a change in the contract, nothing else.
    Re-bake with ``test_rebake`` and read the diff, as with the client goldens.
    """

    GOLDEN = Path(__file__).resolve().parents[1] / "golden" / "defs" / "families.json"

    @staticmethod
    def text() -> str:
        """The five-family table as bytes: sorted keys, so the order a walk happened in is not in the file."""
        pydantic = pytest.importorskip("pydantic")
        if not pydantic.VERSION.startswith("2."):
            pytest.skip("the five-family table is written by a pydantic v2 model")
        defs: dict[str, Any] = {}
        schemas.schema_of(Receipt, defs=defs)
        return json.dumps(defs, indent=2, sort_keys=True) + "\n"

    def test_the_file_is_the_golden(self) -> None:
        expected = self.GOLDEN
        assert expected.is_file(), f"bake it: pytest {__file__} -k rebake"
        assert self.text() == expected.read_text(encoding="utf-8"), (
            f"$defs drifted from {expected}; if the change is intended, re-bake and read `git diff`"
        )

    def test_rebake(self, request: pytest.FixtureRequest) -> None:
        """Write the golden instead of comparing -- opt-in, because rebaking on every run compares nothing."""
        if not request.config.getoption("--update-goldens", default=False):
            pytest.skip("pass --update-goldens to re-bake the $defs golden")
        self.GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        self.GOLDEN.write_text(self.text(), encoding="utf-8")


def _self_contained(annotation: Any) -> dict[str, Any]:
    """``{"$ref": ..., "$defs": ...}``: the definition of ``annotation`` with every table it needs."""
    defs = defs_of(annotation)
    name = f"{annotation.__module__}.{annotation.__qualname__}"
    return {"$ref": f"#/$defs/{name}", "$defs": defs}


# The scenarios of `core/schemas.feature`: the same facts as the classes above, said in
# the language a reader of the feature files reads. They exist so the surface has a
# scenario as well as a unit test (TASK-63), and so a change to what a return *says*
# shows up in the document that describes it, not only in the table it builds.


class Unmodelled:
    """A class `strict` refuses: it is none of the named families."""

    note: str


@given("an app whose command returns an invoice", target_fixture="app")
def an_app_whose_command_returns_an_invoice() -> App[Any]:
    app: App[Ctx] = App("shop", ctx=Ctx)

    @app.cmd
    def show() -> Order:
        """Show one."""
        return Order(number=1, sku=Sku("a"), colour=Colour.RED, shipping=Shipping(Address(street="x")))

    return app


@given("an app whose command returns a string", target_fixture="app")
def an_app_whose_command_returns_a_string() -> App[Any]:
    app: App[Ctx] = App("shop", ctx=Ctx)

    @app.cmd
    def greet() -> str:
        """Greet."""
        return "hello"

    return app


@given("an app whose command returns a model the document cannot describe", target_fixture="app")
def an_app_whose_command_returns_an_unmodelled_class() -> App[Any]:
    app: App[Ctx] = App("shop", ctx=Ctx)

    @app.cmd
    def plain() -> Unmodelled:
        """A class strict refuses."""
        return Unmodelled()

    return app


@when(parsers.parse('I ask the app for its IR with "{word}"'), target_fixture="document")
def i_ask_the_app_for_its_ir_strictly(app: App[Any], word: str) -> dict[str, Any]:
    return app.ir(strict=word == "strict")


@then(parsers.parse('the command "{command}" returns "{kind}" from "{module}"'))
def the_command_returns_from(document: dict[str, Any], command: str, kind: str, module: str) -> None:
    returns = next(item for item in document["commands"] if item["name"] == command)["command"]["returns"]
    assert returns["type"] == kind
    assert [name.rpartition(".")[0] for name in returns["qualnames"]] == [module]


@then(parsers.parse('the command "{command}" returns "{kind}" from nothing'))
def the_command_returns_from_nothing(document: dict[str, Any], command: str, kind: str) -> None:
    returns = next(item for item in document["commands"] if item["name"] == command)["command"]["returns"]
    assert (returns["type"], returns["qualnames"]) == (kind, [])


@then(parsers.parse('the definition of "{name}" is a "{kind}" whose required fields are "{fields}"'))
def the_definition_of(document: dict[str, Any], name: str, kind: str, fields: str) -> None:
    body = next(body for key, body in document["$defs"].items() if key.endswith(f".{name}"))
    assert body["x-narthex-model"] == kind
    assert body["required"] == [field.strip() for field in fields.split(",")]


@then("the document has no definitions")
def the_document_has_no_definitions(document: dict[str, Any]) -> None:
    assert "$defs" not in document


@then(parsers.parse('the problems say "{text}" at "{path}"'))
def the_problems_say(document: dict[str, Any], text: str, path: str) -> None:
    found = [item for item in document["problems"] if text in item["message"]]
    assert found, document["problems"]
    assert found[0]["path"] == [path]
