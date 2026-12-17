"""``narthex doctor`` and the project-level commands.

Run from the project root::

    pytest
"""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING

from pytest_bdd import scenarios
from tests.cli.support import run

if TYPE_CHECKING:
    from types import ModuleType

    import pytest

scenarios("cli/doctor.feature")


class TestDoctor:
    def test_every_check_is_a_row(self) -> None:
        code, _, out, _ = run("--json", "doctor")
        assert code == 0
        rows = json.loads(out)
        assert {row["check"] for row in rows} == {"python", "narthex", "jinja2", "rich"}
        assert all(set(row) == {"check", "found", "what"} for row in rows)

    def test_a_missing_package_names_the_runtime_extra_that_installs_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The doctor points at the runtime extra that actually provides a missing library."""
        import_module = importlib.import_module

        def without_jinja2(name: str, package: str | None = None) -> ModuleType:
            if name == "jinja2":
                raise ImportError("jinja2 is unavailable in this test")
            return import_module(name, package)

        monkeypatch.setattr(importlib, "import_module", without_jinja2)
        code, _, out, _ = run("doctor")
        assert code == 0
        assert "pip install narthex[templates]" in out
        assert "narthex[toolchain]" not in out

    def test_unimplemented_commands_are_not_registered(self) -> None:
        code, _, out, _ = run("--help")
        assert code == 0
        listed = {line.strip().split(maxsplit=1)[0] for line in out.splitlines() if line.startswith("  ") and line.strip()}
        assert listed.isdisjoint({"dev", "lsp", "openapi", "asyncapi"})
