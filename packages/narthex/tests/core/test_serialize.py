"""The IR: what a command function becomes and how the current document is read.

Run from the project root::

    pytest
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import hypothesis
import pytest
from hypothesis import strategies as st

from narthex import App, AppContext, CommandGroup, Field, NarthexError, StartupError
from narthex.core import serialize
from narthex.core.declarations.serialized import SerializedCommand
from tests.core.declarations.support import Ctx, greet, tools


@dataclass
class Address:
    """A model two levels down, so the closure of ``Order`` has something to prove."""

    street: str


@dataclass
class Invoice:
    """A model a command returns."""

    number: int
    customer: str
    address: Address | None = None


@dataclass
class Order:
    """A model that is a container of another model."""

    lines: list[Invoice]


@dataclass
class Line:
    """A model reached only through a ``tuple[X, ...]``."""

    sku: str


@dataclass
class Batch:
    """A model whose one field is a homogeneous tuple of another model."""

    rows: tuple[Line, ...]


@dataclass
class Node:
    """A model that contains itself: the one thing a ``$defs`` table cannot describe yet."""

    children: list[Node]


class TestCommand:
    def test_a_command_function_becomes_a_descriptor(self) -> None:
        def greet(ctx: AppContext[Any], *, name: str = Field("world", help="Who to greet")) -> str:
            """Say hello."""
            return f"Hello, {name}!"

        declared = '        def greet(ctx: AppContext[Any], *, name: str = Field("world", help="Who to greet")) -> str:'
        descriptor = serialize.command(greet)
        assert (descriptor["name"], descriptor["summary"], descriptor["returns"]) == (
            "greet",
            "Say hello.",
            {"kind": "return", "type": "str", "qualnames": []},
        )
        assert descriptor["context"]
        assert [item["flag"] for item in descriptor["params"]] == ["--name"]
        assert descriptor["depends"] == []
        assert descriptor["problems"] == []
        assert descriptor["file"] == __file__
        assert descriptor["line"] == Path(__file__).read_text(encoding="utf-8").splitlines().index(declared) + 1
        assert descriptor["source"].startswith("def greet(")

    def test_a_function_that_cannot_be_a_command_says_why(self) -> None:
        def bad(*args: str) -> str:
            """Take what a handler may not."""
            return ""

        descriptor = serialize.command(bad)
        assert descriptor["params"] == []
        assert [(item["path"], item["message"]) for item in descriptor["problems"]] == [(["bad"], "a handler may not take *args or **kwargs")]


class TestIr:
    """Version checks and the deliberately lightweight traversal boundary."""

    def test_a_document_says_which_version_it_is(self) -> None:
        document = App("demo").document()
        assert (document["ir"], serialize.version(document)) == (1, 1)
        with pytest.raises(NarthexError, match="missing IR version"):
            serialize.version({"name": "demo"})
        with pytest.raises(NarthexError, match="missing IR version"):
            list(serialize.walk({"name": "demo"}))

    def test_walk_checks_the_version_but_does_not_validate_unknown_keys(self) -> None:
        descriptor = {"name": "status", "typee": "int"}
        document = {
            "ir": 1,
            "kind": "app",
            "name": "demo",
            "param": [],
            "commands": [{"name": "status", "command": descriptor}],
        }
        assert list(serialize.walk(document, ("demo",))) == [(("demo", "status"), descriptor)]

    @pytest.mark.parametrize("unsupported", [0, 2, 99, True, "1", None])
    def test_unsupported_versions_are_rejected_without_migration(self, unsupported: Any) -> None:
        document = {"ir": unsupported, "kind": "app", "name": "demo"}
        with pytest.raises(NarthexError, match="unsupported IR version"):
            serialize.version(document)

    def test_unchecked_walk_shares_the_traversal_without_a_version_requirement(self) -> None:
        document = {"name": "demo", "commands": [{"name": "status", "command": {"name": "status"}}]}
        assert list(serialize.walk_unchecked(document, ("demo",))) == [(("demo", "status"), {"name": "status"})]

    def test_a_group_is_serialized_on_its_own(self) -> None:
        document = serialize.tree(tools())
        assert (document["ir"], document["kind"], document["name"], document["problems"]) == (1, "group", "tools", [])
        assert [item["name"] for item in document["commands"]] == ["hello"]
        assert "settings" not in document

    def test_a_group_that_does_not_build_is_its_problems(self) -> None:
        group: CommandGroup[Ctx] = CommandGroup("broken")

        @group.cmd
        def bad(*args: str) -> None:
            """Take anything."""

        document = serialize.tree(group)
        assert (document["kind"], document["name"]) == ("group", "broken")
        assert [(item["path"], item["message"]) for item in document["problems"]] == [(["broken", "bad"], "a handler may not take *args or **kwargs")]
        assert serialize.unbuildable(group, []) == {"ir": 1, "kind": "group", "name": "broken", "problems": []}

    def test_an_app_that_does_not_build_is_its_problems(self) -> None:
        app: App[Ctx] = App("broken", ctx=Ctx)

        @app.cmd
        def bad(*args: str) -> None:
            """Take anything."""

        with pytest.raises(StartupError):
            app.ir()
        document = app.document()
        assert (document["kind"], document["name"]) == ("app", "broken")
        assert [(item["path"], item["message"]) for item in document["problems"]] == [(["broken", "bad"], "a handler may not take *args or **kwargs")]

    def test_hooks_and_renderers_are_descriptors(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(tools())
        declared = app.document()["apps"][0]
        assert [(item["kind"], item["when"], item["name"]) for item in declared["hooks"]] == [("hook", "before", "note")]
        assert [(item["kind"], item["name"]) for item in declared["renderers"]] == [("renderer", "dict[str, Any]")]

    def test_a_command_read_back_is_what_was_written(self) -> None:
        descriptor = serialize.command(greet)
        assert SerializedCommand(descriptor).to_ir(source=True) == descriptor


class TestProperties:
    """What holds of the document of any app."""

    @hypothesis.given(declared=st.lists(st.from_regex(r"[a-z][a-z0-9-]{0,9}", fullmatch=True), unique=True, max_size=6), help=st.text())
    def test_the_document_of_an_app_is_json_and_names_every_command_it_declared(self, declared: list[str], help: str) -> None:
        app: App[Any] = App("probe", help=help)
        for name in declared:
            app.cmd(name)(lambda: None)

        document = app.document()
        assert json.loads(json.dumps(document)) == document
        assert serialize.version(document) == 1
        assert [item["name"] for item in document["commands"]] == declared


class TestQualnames:
    """The return carries the import path of what it names, and ``$defs`` describes it.

    Three readers want three different things from one annotation, and the IR has
    to serve all of them without any of them having the app imported: a person
    reading help wants ``Invoice``, a client generator wants ``shop.models.Invoice``,
    and a language server wants the fields. Hence ``type``, ``qualnames`` and
    ``$defs`` belong together in the current v1 format.
    """

    def test_every_return_naming_a_model_carries_its_import_path(self) -> None:
        """AC#1: the qualified name is the model's, not the handler's, and it is the import path."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def invoice() -> Invoice:
            """One."""
            return Invoice(1, "a")

        @app.cmd
        def invoices() -> list[Invoice]:
            """Many."""
            return []

        returns = {item["name"]: item["command"]["returns"] for item in app.document()["commands"]}
        assert returns["invoice"] == {"kind": "return", "type": "Invoice", "qualnames": [f"{__name__}.Invoice"]}
        assert returns["invoices"] == {"kind": "return", "type": "list[Invoice]", "qualnames": [f"{__name__}.Invoice"]}

    def test_a_primitive_return_carries_nothing_to_import(self) -> None:
        """AC#4: ``str`` and ``int`` need no import, so the list is empty rather than absent."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def name() -> str:
            """A name."""
            return "x"

        @app.cmd
        def count() -> int:
            """A count."""
            return 0

        @app.cmd
        def nothing() -> None:
            """Nothing."""

        returns = {item["name"]: item["command"]["returns"] for item in app.document()["commands"]}
        assert returns["name"] == {"kind": "return", "type": "str", "qualnames": []}
        assert returns["count"] == {"kind": "return", "type": "int", "qualnames": []}
        assert returns["nothing"] == {"kind": "return", "type": None, "qualnames": []}
        assert "$defs" not in app.document()

    def test_a_model_is_described_in_defs_and_the_return_points_at_it(self) -> None:
        """AC#1's other half: ``$defs`` names the model by import path and says what kind it is."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def invoice() -> Invoice:
            """One."""
            return Invoice(1, "a")

        document = app.document()
        body = document["$defs"][f"{__name__}.Invoice"]
        assert body["x-narthex-model"] == "dataclass"
        assert body["type"] == "object"
        assert body["properties"]["number"] == {"type": "integer"}
        assert body["properties"]["customer"] == {"type": "string"}
        assert body["required"] == ["number", "customer"]

    def test_a_model_that_is_a_container_of_models_reaches_every_definition(self) -> None:
        """The table is a closure: ``Order`` names ``Invoice`` names ``Address``, and all three are in it."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def order() -> Order:
            """One order."""
            return Order([])

        defs = app.document()["$defs"]
        assert sorted(defs) == sorted(f"{__name__}.{name}" for name in ("Order", "Invoice", "Address"))
        assert defs[f"{__name__}.Order"]["properties"]["lines"]["items"] == {"$ref": f"#/$defs/{__name__}.Invoice"}
        assert defs[f"{__name__}.Invoice"]["properties"]["address"] == {"anyOf": [{"$ref": f"#/$defs/{__name__}.Address"}, {"type": "null"}]}

    def test_a_homogeneous_tuple_reaches_its_item_model(self) -> None:
        """``tuple[Invoice, ...]`` is an array of invoices; the ``...`` is not a second type.

        This is the spelling a command returning a fixed-but-unbounded number of
        records tends to use, and treating it as positional made the table drop the
        model silently: the return said "array of unknown items" and ``$defs`` never
        heard of ``Invoice``.
        """
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def lines() -> tuple[Line, ...]:
            """Many."""
            return ()

        document = app.document()
        assert document["$defs"][f"{__name__}.Line"]["x-narthex-model"] == "dataclass"
        assert document["commands"][0]["command"]["returns"]["qualnames"] == [f"{__name__}.Line"]

    def test_a_homogeneous_tuple_is_an_array_of_its_item(self) -> None:
        """The same fact inside a model field, where the item is reached by walking."""
        from narthex.core import schemas

        defs: dict[str, Any] = {}
        schemas.schema_of(Batch, defs=defs)
        assert defs[f"{__name__}.Batch"]["properties"]["rows"] == {"type": "array", "items": {"$ref": f"#/$defs/{__name__}.Line"}}
        assert f"{__name__}.Line" in defs

    def test_a_positional_tuple_says_it_does_not_know_its_items(self) -> None:
        """``tuple[int, str]`` is positional, and this version does not write ``prefixItems``."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def pair() -> tuple[int, str]:
            """A pair."""
            return 1, "a"

        assert app.document()["commands"][0]["command"]["returns"]["type"] == "tuple[int, str]"
        # Nothing to import, so there is no table at all -- an absent key, not an empty one.
        assert "$defs" not in app.document()

    def test_a_recursive_model_is_refused_by_name_and_the_rest_is_still_written(self) -> None:
        """A cycle is refused rather than walked, and the refusal is a problem on the document, not a crash."""
        app: App[Ctx] = App("shop", ctx=Ctx)

        @app.cmd
        def tree() -> Node:
            """A tree."""
            return Node([])

        @app.cmd
        def invoice() -> Invoice:
            """One."""
            return Invoice(1, "a")

        document = app.document()
        refused = [item for item in document["problems"] if "recursive" in item["message"]]
        assert len(refused) == 1
        assert refused[0]["path"] == ["tree"]
        assert (f"{__name__}.Node -> {__name__}.Node") in refused[0]["message"]
        assert f"{__name__}.Node" not in document["$defs"]
        assert f"{__name__}.Invoice" in document["$defs"]

    def test_a_model_defined_inside_a_function_is_refused_with_its_path(self) -> None:
        """A class defined inside a function cannot be resolved, and the refusal names where.

        The refusal has to be locatable: an app with one bad return among twenty must
        say which one, and it must say it once, without repeating the command name.
        """

        def build() -> App[Any]:
            @dataclass
            class Local:
                x: int

            app: App[Any] = App("demo")
            inner: App[Any] = App("inner")
            app.include(inner)

            @app.cmd
            def go() -> Local:
                """Go."""
                return Local(1)

            @inner.cmd
            def deep() -> Local:
                """Deep."""
                return Local(1)

            return app

        document = build().document()
        # A class a function defines cannot be resolved from the function's annotations
        # at all, so this is caught as a declaration problem before a schema is asked
        # for -- which is the better refusal, and one per command, located by path.
        assert [item["message"] for item in document["problems"]] == [
            "cannot resolve the annotations of go",
            "cannot resolve the annotations of deep",
        ]
        assert [item["path"] for item in document["problems"]] == [["demo", "go"], ["demo", "inner", "deep"]]
        assert "$defs" not in document
