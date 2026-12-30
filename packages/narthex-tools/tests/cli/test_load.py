"""``narthex`` finds the app of a target: a module, a script entry point, a package.

Run from the project root::

    pytest
"""

from __future__ import annotations

import pytest
from tests.cli.support import BROKEN, DEMO_CLI, DEMO_PYPROJECT, TOOL, TWO_ROOTS
from tests.support import ROOT, Sandbox

from narthex import NarthexError
from narthex.core import serialize
from narthex_tools.domain import NarthexProject
from narthex_tools.providers import project_loader, toolchain

load_app = toolchain.load
read_project = project_loader.read_project


class TestLoading:
    def test_a_module_with_a_root_and_its_sub_apps(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool.py": TOOL})
        assert sandbox.load("tool").name == "tool"
        assert sandbox.load("tool:app").name == "tool"
        assert sandbox.load("tool:invoice").name == "invoice"

    def test_a_module_with_two_roots_must_be_told_which(self, sandbox: Sandbox) -> None:
        sandbox.project({"two.py": TWO_ROOTS})
        with pytest.raises(NarthexError) as caught:
            sandbox.load("two")
        assert "more than one root App: one, two" in str(caught.value)

    def test_a_target_must_name_an_app(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool.py": TOOL})
        with pytest.raises(NarthexError) as caught:
            sandbox.load("tool:missing")
        assert "has no attribute 'missing'" in str(caught.value)
        with pytest.raises(NarthexError) as caught:
            sandbox.load("tool:list_invoices")
        assert "is function, not an App" in str(caught.value)

    def test_a_project_is_found_through_its_script_entry_point(self, sandbox: Sandbox) -> None:
        sandbox.project({"pyproject.toml": DEMO_PYPROJECT, "src/demo/__init__.py": "", "src/demo/cli.py": DEMO_CLI})
        assert sandbox.load("").name == "demo"
        assert sandbox.load("demo.cli:app").name == "demo"

    def test_a_script_entry_point_that_cannot_be_imported_is_an_error(self, sandbox: Sandbox) -> None:
        sandbox.project({"pyproject.toml": DEMO_PYPROJECT})
        with pytest.raises(NarthexError) as caught:
            sandbox.load("")
        assert "cannot import 'demo.cli'" in str(caught.value)

    def test_an_explicit_entry_point_loads_a_non_discoverable_module(self, sandbox: Sandbox) -> None:
        sandbox.project(
            {
                "pyproject.toml": '[project]\nname = "demo"\n[tool.narthex]\nentry_point = "demo.cli:app"\n',
                "src/demo/cli.py": DEMO_CLI,
            }
        )
        assert sandbox.load("").name == "demo"

    def test_a_project_is_found_through_its_packages(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        assert sandbox.load("").name == "tool"

    def test_a_directory_without_an_app_is_an_error(self, sandbox: Sandbox) -> None:
        sandbox.project({"notes.txt": "nothing here"})
        with pytest.raises(NarthexError) as caught:
            sandbox.load("")
        assert "no app found" in str(caught.value)

    def test_the_projects_of_this_repository(self) -> None:
        project = read_project(ROOT)
        assert project is not None
        assert project.name == "narthex-tools"
        assert project.package == "narthex_tools"
        assert project.root == ROOT
        assert project.entry_points == [("narthex", "narthex_tools.app", "main")]
        assert load_app("", path=ROOT).name == "narthex"
        assert load_app("narthex_tools.app:app", path=ROOT).name == "narthex"

    def test_project_loading_uses_the_static_domain_model(self, sandbox: Sandbox) -> None:
        sandbox.project({"pyproject.toml": DEMO_PYPROJECT})
        project = read_project(sandbox.tmp)
        assert isinstance(project, NarthexProject)
        assert project.root == sandbox.tmp.resolve()
        assert project.package == "demo"
        assert project.entry_points == [("demo", "demo.cli", "main")]


class TestDocument:
    def test_a_tree_is_groups_of_descriptors(self, sandbox: Sandbox) -> None:
        sandbox.project({"tool/__init__.py": "", "tool/cli.py": TOOL})
        document = load_app("", path=sandbox.tmp).document(base=sandbox.tmp)
        assert (document["name"], document["problems"]) == ("tool", [])
        invoice = document["apps"][0]
        assert invoice["name"] == "invoice"
        command = invoice["commands"][0]["command"]
        assert (command["name"], command["file"]) == ("list-invoices", "tool/cli.py")
        assert "source" not in command
        with_source = load_app("", path=sandbox.tmp).document(source=True)
        assert "source" in with_source["apps"][0]["commands"][0]["command"]
        paths = [path for path, _ in serialize.walk(document, ("tool",))]
        assert ("tool", "invoice", "list-invoices") in paths
        assert ("tool", "shell", "completion") in paths

    def test_an_app_that_does_not_build_is_its_problems(self, sandbox: Sandbox) -> None:
        sandbox.project({"broken/__init__.py": "", "broken/cli.py": BROKEN})
        document = load_app("", path=sandbox.tmp).document()
        assert document["name"] == "broken"
        assert len(document["problems"]) == 1
        assert "commands" not in document
