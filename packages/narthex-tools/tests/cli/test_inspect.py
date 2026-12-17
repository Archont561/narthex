"""``narthex docs`` and ``explain``: what an app says about itself.

Run from the project root::

    pytest
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from pytest_bdd import scenarios
from tests.cli.support import run

if TYPE_CHECKING:
    from tests.support import Sandbox

scenarios("cli/docs.feature")
scenarios("cli/explain.feature")


class TestDocs:
    def test_one_section_per_command(self) -> None:
        code, _, out, _ = run("docs")
        assert code == 0
        assert out.count("\n### ") == 22

    def test_a_section_holds_the_help_of_its_inputs(self) -> None:
        code, _, out, _ = run("docs")
        assert code == 0
        assert "The app: module:attribute, a module with one App, or a project directory" in out

    def test_out_writes_the_page(self, sandbox: Sandbox) -> None:
        code, _, _, err = run("docs", "--target", "narthex_tools.cli:app", "--out", "commands.md", cwd=sandbox.tmp)
        assert code == 0, err
        assert (sandbox.tmp / "commands.md").read_text(encoding="utf-8").startswith("# narthex")


class TestExplain:
    def test_the_values_are_the_ones_the_handler_would_receive(self) -> None:
        code, _, out, err = run("--json", "explain", "--", "check", "--target", "narthex_tools.cli:app")
        assert code == 0, err
        assert '"called":true' in out
        record = json.loads(out)
        assert record["path"] == ["narthex", "check"]
        assert record["values"]["target"] == "narthex_tools.cli:app"
        assert record["called"] is True

    def test_a_default_is_what_the_line_did_not_say(self) -> None:
        """``values`` holds what the line gave; the default is what the input declares."""
        code, _, out, _ = run("--json", "explain", "--", "check")
        assert code == 0
        record = json.loads(out)
        assert record["values"] == {}
        target = next(item for item in record["inputs"] if item["name"] == "target")
        assert target["default"] == "."

    def test_a_typo_fails_the_way_a_run_fails(self) -> None:
        code, _, _, err = run("explain", "--", "nonsense")
        assert code == 2
        assert "unknown command 'nonsense'" in err

    def test_a_group_has_no_run_to_explain(self) -> None:
        code, _, _, err = run("explain", "--", "agents")
        assert code == 1
        assert "is a group" in err
