"""``narthex new``: the tool it scaffolds, and what it writes.

Run from the project root::

    pytest
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios
from tests.cli.support import GOLDEN, python, run
from tests.support import SRC, Sandbox

from narthex.core.errors import Conflict
from narthex_tools.domain import load_project, project_layout
from narthex_tools.providers import Scaffold

scenarios("cli/new.feature")

#: A terminal wide enough that a sentence in an error tree does not wrap.
WIDE = "1000"


class TestNew:
    def new(self, sandbox: Sandbox, *argv: str) -> tuple[int, list[Any], str, str]:
        """``narthex new`` in the sandbox; wide, so a sentence in the error tree does not wrap."""
        return run("new", *argv, cwd=sandbox.tmp, env={"COLUMNS": WIDE})

    def test_the_new_tool_runs_and_passes_its_own_tests(self, sandbox: Sandbox) -> None:
        code, records, _, err = self.new(sandbox, "demo-tool")
        assert code == 0, err
        assert records[0]["package"] == "demo_tool"
        assert records[0]["name"] == "demo-tool"
        assert "wrote 21 files" in err
        assert len(records[0]["files"]) == 21
        project = sandbox.tmp / "demo-tool"
        path = f"{project / 'src'}{os.pathsep}{SRC}"
        done = python("demo_tool", "hello", "--name", "Ada", cwd=project, path=path)
        assert (done.returncode, done.stdout) == (0, "Hello, Ada!\n"), done.stderr
        # The whole point of shipping `features/`: `pytest` in the new project runs the
        # scenarios as well as the unit tests, so it has to be 4 and not 2. A scaffold
        # whose scenarios were never collected would look green and prove nothing.
        done = python("pytest", "-q", "--no-header", "-p", "no:cacheprovider", cwd=project, path=path)
        assert done.returncode == 0, done.stdout + done.stderr
        assert "4 passed" in done.stdout, done.stdout
        # And the two halves are runnable on their own, which is what the README says.
        unit = python("pytest", "tests/test_cli.py", "-q", "--no-header", "-p", "no:cacheprovider", cwd=project, path=path)
        assert "2 passed" in unit.stdout, unit.stdout + unit.stderr
        features = python("pytest", "tests/test_features.py", "-q", "--no-header", "-p", "no:cacheprovider", cwd=project, path=path)
        assert "2 passed" in features.stdout, features.stdout + features.stderr
        code, _, out, _ = run("check", "--path", str(project))
        assert code == 0, out
        assert out.startswith("demo-tool: ok, 6 command(s), 8 input(s)")

    def test_the_files_are_what_the_templates_render(self, sandbox: Sandbox) -> None:
        tool = Scaffold().plan("demo-tool", cwd=sandbox.tmp)
        golden = json.loads((GOLDEN / "scaffold" / "demo-tool.json").read_text())
        assert tool.files == golden
        assert len(tool.files) == 21

    def test_entry_shims_are_marked_hashed_and_deterministic(self, sandbox: Sandbox) -> None:
        tool = Scaffold().plan("demo-tool", cwd=sandbox.tmp)

        assert tool == Scaffold().plan("demo-tool", cwd=sandbox.tmp)
        assert len(tool.files) == 21
        assert set(tool.generated) == {"src/demo_tool/__init__.py", "src/demo_tool/__main__.py"}
        forbidden = {"cli", "clientgen", "command_groups", "templates", "project"}
        assert not any(forbidden.intersection(relative.split("/")) for relative in tool.files)
        for relative, declaration in tool.generated.items():
            text = tool.files[relative]
            assert text.startswith("# narthex:generated\n")
            assert declaration.sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
            assert declaration.overwrite == "protect"

    def test_the_generated_manifest_validates_the_scaffold(self, sandbox: Sandbox) -> None:
        tool = Scaffold().plan("demo-tool", cwd=sandbox.tmp)
        assert len(Scaffold().write(tool)) == 21
        declared = load_project(tool.root)

        assert declared is not None
        assert len(declared.generated) == 2
        assert project_layout(declared, canonical=True).validate(tool.root).ok

    def test_a_modified_generated_shim_is_reported_as_stale(self, sandbox: Sandbox) -> None:
        tool = Scaffold().plan("demo-tool", cwd=sandbox.tmp)
        Scaffold().write(tool)
        (tool.root / "src/demo_tool/__main__.py").write_text("user edit\n", encoding="utf-8")
        declared = load_project(tool.root)

        assert declared is not None
        report = project_layout(declared, canonical=True).validate(tool.root)
        assert [issue.path for issue in report.errors] == ["src/demo_tool/__main__.py"]

    def test_identical_scaffold_files_are_not_rewritten(self, sandbox: Sandbox) -> None:
        scaffold = Scaffold()
        tool = scaffold.plan("demo-tool", cwd=sandbox.tmp)
        scaffold.write(tool)
        before = {relative: (sandbox.tmp / "demo-tool" / relative).stat().st_mtime_ns for relative in tool.files}

        assert scaffold.write(tool) == []
        assert before == {relative: (sandbox.tmp / "demo-tool" / relative).stat().st_mtime_ns for relative in tool.files}

    def test_a_modified_generated_file_is_refused_before_any_write(self, sandbox: Sandbox) -> None:
        scaffold = Scaffold()
        tool = scaffold.plan("demo-tool", cwd=sandbox.tmp)
        changed = tool.root / "src/demo_tool/__main__.py"
        changed.parent.mkdir(parents=True)
        changed.write_text("user edit\n", encoding="utf-8")

        with pytest.raises(Conflict, match="different content"):
            scaffold.write(tool)

        assert changed.read_text(encoding="utf-8") == "user edit\n"
        assert not (tool.root / "README.md").exists()
        written = scaffold.write(tool, force=True)
        assert len(written) == 21
        assert changed.read_text(encoding="utf-8") == tool.files["src/demo_tool/__main__.py"]

    def test_a_modified_user_owned_file_is_also_protected(self, sandbox: Sandbox) -> None:
        scaffold = Scaffold()
        tool = scaffold.plan("demo-tool", cwd=sandbox.tmp)
        scaffold.write(tool)
        readme = tool.root / "README.md"
        readme.write_text("my documentation\n", encoding="utf-8")

        with pytest.raises(Conflict, match="different content"):
            scaffold.write(tool)

        assert readme.read_text(encoding="utf-8") == "my documentation\n"

    def test_a_project_may_replace_what_new_writes(self, sandbox: Sandbox, monkeypatch: pytest.MonkeyPatch) -> None:
        override = sandbox.tmp / "templates" / "cli" / "scaffold"
        override.mkdir(parents=True)
        (override / "README.md.j2").write_text("# {{ name }} ({{ package }})\n")
        monkeypatch.chdir(sandbox.tmp)
        code, _, _, err = self.new(sandbox, "mine")
        assert code == 0, err
        assert (sandbox.tmp / "mine" / "README.md").read_text() == "# mine (mine)\n"
        assert '[project.scripts]\nmine = "mine.app:main"' in (sandbox.tmp / "mine" / "pyproject.toml").read_text()

    def test_a_dry_run_writes_nothing(self, sandbox: Sandbox) -> None:
        code, records, _, _ = self.new(sandbox, "dry-tool", "--dry-run")
        assert code == 0
        assert records[0] == {"dry_run": True, "steps": [f"write 21 file(s) under {sandbox.tmp / 'dry-tool'}"]}
        assert not (sandbox.tmp / "dry-tool").exists()

    def test_existing_files_are_kept_unless_forced(self, sandbox: Sandbox) -> None:
        assert self.new(sandbox, "twice")[0] == 0
        code, _, _, err = self.new(sandbox, "twice")
        assert code == 5
        assert "already exists" in err
        assert self.new(sandbox, "twice", "--force")[0] == 0

    def test_new_preserves_a_modified_entry_shim_until_forced(self, sandbox: Sandbox) -> None:
        assert self.new(sandbox, "editable")[0] == 0
        shim = sandbox.tmp / "editable/src/editable/__main__.py"
        shim.write_text("user edit\n", encoding="utf-8")

        code, _, _, err = self.new(sandbox, "editable")
        assert code == 5, err
        assert shim.read_text(encoding="utf-8") == "user edit\n"
        assert self.new(sandbox, "editable", "--force")[0] == 0
        assert shim.read_text(encoding="utf-8").startswith("# narthex:generated\n")

    def test_the_directory_and_the_package_can_be_chosen(self, sandbox: Sandbox) -> None:
        code, records, _, _ = self.new(sandbox, "mytool", "--directory", "tools/mytool", "--package", "my_tool")
        assert code == 0
        assert records[0]["directory"] == str(sandbox.tmp / "tools" / "mytool")
        assert (sandbox.tmp / "tools" / "mytool" / "src" / "my_tool" / "app.py").is_file()

    def test_a_name_that_is_not_a_command_name_is_refused(self, sandbox: Sandbox) -> None:
        code, _, _, err = self.new(sandbox, "bad name")
        assert code == 1
        assert "is not a valid command name" in err
        assert not (sandbox.tmp / "bad name").exists()


@given(parsers.parse('the file "{name}" holds {text}'))
def the_file_holds(sandbox: Sandbox, name: str, text: str) -> None:
    sandbox.project({name: text + "\n"})
