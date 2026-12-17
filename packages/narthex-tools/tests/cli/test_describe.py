"""``narthex commands`` and ``narthex ir``: what a target declares.

Run from the project root::

    pytest
"""

from __future__ import annotations

import importlib
import json
import shutil
import sys
from typing import TYPE_CHECKING

from tests.cli.support import TOOL, TOOL_LONG, run

if TYPE_CHECKING:
    from tests.support import Sandbox


class TestCommands:
    def test_every_command_path_is_listed(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, records, out, _ = run("commands", "--path", str(sandbox.tmp))
        assert code == 0
        paths = [
            "tool invoice list-invoices",
            "tool shell",
            "tool shell completion",
            "tool shell completions",
            "tool shell install",
            "tool shell uninstall",
        ]
        assert records[0] == paths
        assert out.splitlines() == paths

    def test_the_ir_is_indented_json(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, records, _, _ = run("ir", "--path", str(sandbox.tmp))
        assert code == 0
        assert json.loads(records[0])["name"] == "tool"
        assert '\n  "name": "tool"' in records[0]


class TestManifest:
    """``narthex manifest``: the IR as the file, and the check that the file still matches."""

    def test_the_manifest_is_the_ir_and_says_so(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, records, _, _ = run("manifest", "--path", str(sandbox.tmp))
        assert code == 0
        assert json.loads(records[0])["name"] == "tool"
        # The keys keep the order the serializer builds them in, so a diff reads as the tree.
        assert records[0].index('"ir"') < records[0].index('"name"')

    def test_the_same_app_writes_the_same_manifest_twice(self, sandbox: Sandbox) -> None:
        """AC4: identical across runs, byte for byte -- a launcher embeds these bytes."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        first = run("manifest", "--path", str(sandbox.tmp))[1][0]
        second = run("manifest", "--path", str(sandbox.tmp))[1][0]
        assert first == second

    def test_the_manifest_on_stdout_is_the_file(self, sandbox: Sandbox) -> None:
        """``narthex manifest > narthex.json`` has to write a file, and a file is the bytes.

        The long description is the point: Rich wraps a line to the terminal's
        width, and a wrap inside a JSON string is a raw newline, which no parser
        accepts. So this asserts the two things a redirect needs -- that stdout
        parses, and that it is exactly what ``--check`` will later compare.
        """
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL_LONG})
        code, records, out, err = run("manifest", "--path", str(sandbox.tmp))
        assert code == 0, err
        assert json.loads(out)["name"] == "tool"
        assert out == records[0]
        (sandbox.tmp / "narthex.json").write_text(out, encoding="utf-8")
        code, _, _, err = run("manifest", "--check", "--path", str(sandbox.tmp))
        assert code == 0, err

    def test_a_long_description_survives_the_redirect(self, sandbox: Sandbox) -> None:
        """A description long enough to wrap at eighty columns keeps its own newlines and gains no others."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL_LONG})
        _, _, out, _ = run("manifest", "--path", str(sandbox.tmp))
        manifest = json.loads(out)
        command = next(item["command"] for item in manifest["commands"] if item["command"]["name"] == "deploy")
        assert "\n" not in command["description"]
        assert len(command["description"]) > 100

    def test_a_written_manifest_is_not_stale(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        text = run("manifest", "--path", str(sandbox.tmp))[1][0]
        (sandbox.tmp / "narthex.json").write_text(text, encoding="utf-8")
        code, _, out, err = run("manifest", "--check", "--path", str(sandbox.tmp))
        assert code == 0, err
        assert out == ""

    def test_a_changed_command_makes_the_manifest_stale(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        text = run("manifest", "--path", str(sandbox.tmp))[1][0]
        (sandbox.tmp / "narthex.json").write_text(text, encoding="utf-8")
        (sandbox.tmp / "tool" / "cli.py").write_text(TOOL.replace("List invoices.", "List them all."), encoding="utf-8")
        # Each ``narthex`` run is its own process in real life; here the module has to be
        # read again for the change to be a change: the imported module, and the bytecode
        # cache beside the source, both remember the old file.
        for name in [name for name in sys.modules if name.split(".")[0] == "tool"]:
            sys.modules.pop(name, None)
        shutil.rmtree(sandbox.tmp / "tool" / "__pycache__", ignore_errors=True)
        importlib.invalidate_caches()
        code, _, _, err = run("manifest", "--check", "--path", str(sandbox.tmp))
        assert code == 5, "a stale manifest is a conflict (rule C001), not a usage error"
        assert "stale" in err
        assert "line " in err, "the check names the line that moved"

    def test_a_manifest_that_is_not_json_says_so(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL, "narthex.json": "{not json"})
        code, _, _, err = run("manifest", "--check", "--path", str(sandbox.tmp))
        assert code == 5
        assert "not JSON" in err

    def test_no_manifest_is_not_drift(self, sandbox: Sandbox) -> None:
        """A manifest is written when it is asked for; a project without one is not accused of drift."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, _, _, err = run("manifest", "--check", "--path", str(sandbox.tmp))
        assert code == 0, err
