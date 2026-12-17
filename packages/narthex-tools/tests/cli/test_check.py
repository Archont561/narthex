"""``narthex check``: the linter over a project, and what it reports.

Run from the project root::

    pytest
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from pytest_bdd import given, parsers, scenarios, then
from tests.cli.support import BROKEN, CHANGED, NOISY, TOOL, UNDOCUMENTED, run

if TYPE_CHECKING:
    from tests.support import Result, Sandbox

scenarios("cli/check.feature")


class TestCheck:
    def test_the_project_of_the_working_directory_is_ok(self) -> None:
        code, records, out, _ = run("check")
        assert code == 0
        assert out.startswith("narthex: ok, ")
        assert records[0].ok
        assert records[0].findings == []

    def test_the_report_is_a_json_record_under_json(self) -> None:
        code, _, out, _ = run("--json", "check", "--target", "narthex_tools.cli:app")
        assert code == 0
        report = json.loads(out)
        assert (report["app"], report["ok"], report["findings"]) == ("narthex", True, [])
        assert [path["path"] for path in report["findings"]] == []
        assert report["commands"] >= 6

    def test_gaps_in_the_documentation_are_findings(self, sandbox: Sandbox) -> None:
        sandbox.project({"undocumented/__init__.py": "", "undocumented/cli.py": UNDOCUMENTED})
        code, _, out, _ = run("check", "--path", str(sandbox.tmp))
        assert code == 1
        defined = UNDOCUMENTED.splitlines().index("def bare(x: int = 1) -> int:") + 1
        assert "undocumented: 2 problem(s)" in out
        assert f"undocumented bare (undocumented/cli.py:{defined}): has no docstring, so its help shows nothing" in out
        assert f"undocumented bare (undocumented/cli.py:{defined}): input --x has no help text; give it Option(help=...) or Argument(help=...)" in out

    def test_what_a_command_function_does_is_a_finding_too(self, sandbox: Sandbox) -> None:
        sandbox.project({"noisy/__init__.py": "", "noisy/cli.py": NOISY})
        code, records, out, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 1
        printed = NOISY.splitlines().index('    print("hello")') + 1
        finding = next(item for item in records[0]["findings"] if item["where"] == "noisy loud")
        assert finding["location"] == f"noisy/cli.py:{printed}"
        assert finding["message"].startswith("print() writes to the process's stdout")
        code, _, out, _ = run("check", "--path", str(sandbox.tmp))
        assert code == 1
        assert f"noisy loud (noisy/cli.py:{printed}): print()" in out

    def test_declaration_errors_are_reported_as_the_engine_reports_them(self, sandbox: Sandbox) -> None:
        sandbox.project({"broken/__init__.py": "", "broken/cli.py": BROKEN})
        code, records, _, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 1
        assert records[0]["ok"] == False  # noqa: E712
        assert len(records[0]["findings"]) == 1
        assert "dependency needs_input: parameter 'value' has no default" in records[0]["findings"][0]["message"]

    def test_a_stale_manifest_is_a_finding(self, sandbox: Sandbox) -> None:
        """C001: a ``narthex.json`` the code has moved past is a finding, and it says which line.

        The manifest is written by the tool itself rather than by the test, which
        is the point: what is checked is that the file narthex writes is the file
        narthex accepts. It is written here (the app is the one it describes) and
        compared in a project of its own, because a second ``run`` in the same
        sandbox would import the module the first one cached.
        """
        written = sandbox.tmp / "written"
        written.mkdir()
        (written / "__init__.py").write_text("", encoding="utf-8")
        (written / "cli.py").write_text(TOOL, encoding="utf-8")
        code, records, _, err = run("manifest", "--path", str(written), "--target", "written.cli:app")
        assert code == 0, err
        # A command the manifest has never heard of. The change has to be one the IR
        # carries -- a blank line is not, because the IR does not depend on where a
        # function sits -- and the decorator stays on the function it belongs to.
        stale_project = {"tool/__init__.py": "", "tool/cli.py": TOOL + CHANGED, "narthex.json": records[0]}
        sandbox.project(stale_project)
        code, records, _, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 1
        stale = [item for item in records[0]["findings"] if item["rule"] == "manifest-or-stale"]
        assert len(stale) == 1
        assert stale[0]["message"].startswith("the manifest has gone stale: line ")
        assert stale[0]["path"] == ["tool"]
        code, _, out, _ = run("check", "--path", str(sandbox.tmp))
        assert code == 1
        assert "tool: the manifest has gone stale: line " in out

    def test_no_manifest_is_not_a_finding(self, sandbox: Sandbox) -> None:
        """A project that was never given a manifest is not in drift: nothing was written to go stale."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, records, _, _ = run("check", "--path", str(sandbox.tmp))
        assert code == 0
        assert records[0].findings == []

    def test_a_fresh_manifest_is_not_a_finding(self, sandbox: Sandbox) -> None:
        """Writing the manifest and immediately checking it is the workflow, and it has to be silent."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        code, records, _, err = run("manifest", "--path", str(sandbox.tmp))
        assert code == 0, err
        (sandbox.tmp / "narthex.json").write_text(records[0], encoding="utf-8")
        code, records, out, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 0, out
        assert records[0]["findings"] == []

    def test_a_manifest_that_is_not_json_is_a_finding(self, sandbox: Sandbox) -> None:
        """A file that cannot be read at all is the worst case of stale, not a crash."""
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL, "narthex.json": "{not json"})
        code, records, _, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 1
        stale = [item for item in records[0]["findings"] if item["rule"] == "manifest-or-stale"]
        assert len(stale) == 1
        assert "not JSON" in stale[0]["message"]

    def test_a_project_with_a_broken_app_does_not_also_report_drift(self, sandbox: Sandbox) -> None:
        """One mistake, one finding: the declaration error is the finding, and the manifest is not compared."""
        sandbox.project({"broken/__init__.py": "", "broken/cli.py": BROKEN, "narthex.json": "{not json"})
        code, records, _, _ = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 1
        assert [item["rule"] for item in records[0]["findings"]] == ["problem"]

    def test_an_app_that_cannot_be_imported_is_an_error(self) -> None:
        code, _, _, err = run("check", "--target", "no_such_module:app")
        assert code == 1
        assert "cannot import 'no_such_module'" in err


@given(parsers.parse('the project "{name}" has the command "{command}", which has no docstring and an input without help'))
def the_project_has_an_undocumented_command(sandbox: Sandbox, name: str, command: str) -> None:
    sandbox.project(
        {
            f"{name}/__init__.py": "",
            f"{name}/cli.py": f'''"""An app with gaps in its documentation."""

from narthex import App

app = App("{name}", help="An app with gaps in its documentation.")


@app.cmd
def {command}(x: int = 1) -> int:
    return x
''',
        }
    )


@given(parsers.parse('the project "{name}" has the command "{command}", which prints to the process'))
def the_project_has_a_noisy_command(sandbox: Sandbox, name: str, command: str) -> None:
    sandbox.project(
        {
            f"{name}/__init__.py": "",
            f"{name}/cli.py": f'''"""An app whose command does what a handler must not."""

from narthex import App

app = App("{name}", help="An app whose command does what a handler must not.")


@app.cmd
def {command}(ctx: object) -> None:
    """Print straight to the process."""
    print("hello")
''',
        }
    )


@then(parsers.parse('the JSON output says "{key}" is {value}'))
def the_json_output_says(result: Result, key: str, value: str) -> None:
    assert json.loads(result.out)[key] == json.loads(value)
