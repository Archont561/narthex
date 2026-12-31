"""The explicitly strict Python IR validator and its lightweight-walker boundary."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from narthex import CommandGroup, Field, NarthexError
from narthex.core import serialize


def _document() -> dict[str, Any]:
    group = CommandGroup("demo")

    @group.cmd
    def show(value: str = Field("world")) -> str:
        return value

    return serialize.tree(group)


def _refusal(document: Any) -> str:
    with pytest.raises(NarthexError) as caught:
        serialize.validate_document(document)
    return str(caught.value)


def test_the_strict_validator_accepts_the_python_writer_document() -> None:
    document = _document()
    serialize.validate_document(document)


def test_unknown_and_missing_nested_keys_have_the_native_json_path_messages() -> None:
    unknown = _document()
    unknown["commands"][0]["command"]["params"][0]["typee"] = "int"
    assert _refusal(unknown) == "unknown key 'typee' at commands[0].command.params[0]"

    missing = _document()
    del missing["commands"][0]["command"]["params"][0]["type"]
    assert _refusal(missing) == "missing required key 'type' at commands[0].command.params[0]"


def test_wrong_shapes_and_versions_are_refused_with_json_type_names() -> None:
    wrong_shape = _document()
    wrong_shape["commands"] = 5
    assert _refusal(wrong_shape) == "expected array at commands, found integer"

    assert _refusal([]) == "expected object at the root, found array"
    assert _refusal({}) == "missing IR version; expected 1"
    assert _refusal({"ir": True}) == "unsupported IR version True; this narthex reads 1"


def test_schema_properties_and_payload_locations_are_opaque_data() -> None:
    document = _document()
    payload = {"file": "payload.py", "line": 12, "source": "payload"}
    parameter = document["commands"][0]["command"]["params"][0]
    parameter["default"] = payload
    parameter["choices"] = [payload]
    document["$defs"] = {
        "demo.LocationResult": {
            "properties": {
                "file": {"type": "string"},
                "line": {"type": "integer"},
                "source": {"type": "string"},
            }
        }
    }
    before = deepcopy(document)
    serialize.validate_document(document)
    assert document == before


def test_lightweight_walkers_do_not_become_strict_validators() -> None:
    document = _document()
    document["commands"][0]["command"]["params"][0]["typee"] = "int"
    assert len(list(serialize.walk(document))) == 1
    assert len(list(serialize.walk_unchecked(document))) == 1
