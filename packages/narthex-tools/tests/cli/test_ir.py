"""The tools IR walker's version check and lightweight projection boundary."""

from __future__ import annotations

import pytest

from narthex_tools.contracts.records import ToolError
from narthex_tools.services import ir


def test_walk_checks_the_version_but_does_not_validate_unknown_keys() -> None:
    descriptor = {"name": "status", "typee": "int"}
    document = {
        "ir": 1,
        "kind": "app",
        "name": "demo",
        "param": [],
        "commands": [{"name": "status", "command": descriptor}],
    }
    assert list(ir.walk(document, ("demo",))) == [(("demo", "status"), descriptor)]

    with pytest.raises(ToolError, match="missing IR version"):
        list(ir.walk({"name": "demo"}))
