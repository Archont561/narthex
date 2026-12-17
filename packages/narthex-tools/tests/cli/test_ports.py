"""The services of the command line: what each command takes, and what may be given instead.

Run from the project root::

    pytest
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from tests.cli.support import run

from narthex.core import serialize
from narthex_tools.cli import app
from narthex_tools.cli.contracts.models import NewTool
from narthex_tools.cli.services.scaffold import Scaffold, get_scaffold
from narthex_tools.cli.services.toolchain import Toolchain, get_toolchain

if TYPE_CHECKING:
    import pytest


class TestServices:
    """The commands of ``narthex`` live in modules of their own and take what they work with as dependencies."""

    def test_every_command_is_declared_in_a_module(self) -> None:
        """Each command lives in a module of its own, and the manifest says which.

        This is the one test whose subject *is* where a command comes from, so it reads
        that from the public surface -- ``serialize.command`` already reports the module
        -- rather than importing the modules themselves and handing the boundary rule a
        reason to grow an exception.
        """
        walked = serialize.walk(app.document(), ("narthex",))
        declared = {path[-1]: descriptor["file"] for path, descriptor in walked if len(path) == 2}
        # The tool's commands each live in their own module under
        # `cli/command_groups/`; built-in shell commands live under `shell/`.
        under = {name: file.split("/cli/command_groups/")[-1].removesuffix(".py") for name, file in declared.items()}
        assert all(under[name] == name for name in under if name != "shell"), under
        assert all("/narthex/" in file for file in declared.values()), declared
        assert declared["shell"].endswith("/narthex/shell/commands.py"), declared["shell"]
        assert all(file.endswith(".py") for file in declared.values())
        assert set(app.tree().apps) == {"agents", "shell"}

    def test_every_command_takes_a_service(self) -> None:
        walked = serialize.walk(app.document(), ("narthex",))
        taken = {path[-1]: [item["name"] for item in descriptor["depends"]] for path, descriptor in walked}
        assert taken["check"] == ["get_toolchain"]
        assert taken["commands"] == ["get_toolchain"]
        assert taken["ir"] == ["get_toolchain"]
        assert taken["manifest"] == ["get_toolchain"]
        assert taken["new"] == ["get_scaffold"]
        assert taken["run"] == ["get_toolchain", "get_host"]
        assert taken["version"] == ["get_toolchain"]

    def test_the_toolchain_can_be_replaced(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[tuple[str, Path]] = []

        class Fake(Toolchain):
            def paths(self, target: str, *, path: Path) -> list[str]:
                seen.append((target, path))
                return ["fake one"]

        monkeypatch.setitem(app.dependency_overrides, get_toolchain, lambda: Fake())
        code, records, out, _ = run("commands", "--target", "x:y", "--path", "/somewhere")
        assert (code, records, out) == (0, [["fake one"]], "fake one\n")
        assert seen == [("x:y", Path("/somewhere"))]

    def test_the_scaffold_can_be_replaced(self, monkeypatch: pytest.MonkeyPatch) -> None:
        class Fake(Scaffold):
            def plan(self, name: str, *, directory: str | None = None, package: str | None = None, cwd: Path) -> NewTool:
                return NewTool(name, "fake", "fake", cwd / "fake", {"README.md": "fake"})

        monkeypatch.setitem(app.dependency_overrides, get_scaffold, lambda: Fake())
        with tempfile.TemporaryDirectory() as tmp:
            code, records, _, err = run("new", "thing", cwd=Path(tmp))
            assert code == 0, err
            assert records[0]["package"] == "fake"
            assert (Path(tmp) / "fake" / "README.md").read_text() == "fake"
