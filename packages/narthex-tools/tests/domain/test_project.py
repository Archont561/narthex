"""The static project model, its loader, and its asset provider."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from narthex import NarthexError
from narthex_tools.domain import (
    AssetProvider,
    AssetSpec,
    GeneratedFile,
    LayoutExpectation,
    NarthexProject,
    ProjectValidationError,
    SettingsSpec,
    load_project,
)
from narthex_tools.providers import project_loader

if TYPE_CHECKING:
    from pathlib import Path


def project(path: Path) -> NarthexProject:
    return NarthexProject(
        path=path,
        name="demo-tool",
        package="demo_tool",
        entry_point="demo.cli:app",
        settings=SettingsSpec(model="demo.settings:Settings"),
        layout=(
            LayoutExpectation("src/demo/app.py", required=True),
            LayoutExpectation("src/demo/__main__.py", generated=True),
        ),
        generated=(GeneratedFile("src/demo/__main__.py", "scaffold/__main__.py.j2"),),
        assets=AssetSpec("src/demo/assets", ("email/welcome.txt.j2",)),
        scripts={"demo": "demo.cli:main"},
        dependencies=("narthex",),
    )


class TestProjectModel:
    def test_it_represents_the_project_without_an_application(self, tmp_path: Path) -> None:
        declared = project(tmp_path)
        declared.validate()
        assert declared.root == tmp_path
        assert declared.package == "demo_tool"
        assert declared.entry_point == "demo.cli:app"
        assert declared.settings is not None
        assert declared.settings.model == "demo.settings:Settings"
        assert declared.layout[0].required
        assert declared.generated[0].overwrite == "protect"
        assert declared.assets is not None
        assert declared.assets.files == ("email/welcome.txt.j2",)
        assert declared.entry_points == [("demo", "demo.cli", "main")]

    @pytest.mark.parametrize(
        "changes, message",
        [
            ({"name": "bad name"}, "project name"),
            ({"package": "not-valid"}, "package"),
            ({"entry_point": "not a target"}, "entry_point"),
            ({"settings": SettingsSpec("not a target")}, "settings.model"),
            ({"layout": (LayoutExpectation("../outside.py"),)}, "layout path"),
            ({"generated": (GeneratedFile("src/demo/__main__.py", ""),)}, "generated template"),
            ({"generated": (GeneratedFile("src/demo/__main__.py", "template.j2", sha256="not-a-hash"),)}, "generated sha256"),
            ({"generated": (GeneratedFile("src/demo/__main__.py", "template.j2", required="yes"),)}, "generated required flag"),
            ({"assets": AssetSpec("../assets", ("../secret",))}, "assets.root"),
            ({"assets": AssetSpec("assets", required="yes")}, "assets.required"),
            ({"scripts": {"demo": "bad"}}, "script target"),
            ({"dependencies": ("",)}, "dependencies"),
            ({"codegen": "false"}, "codegen"),
        ],
    )
    def test_invalid_descriptions_are_reported(self, tmp_path: Path, changes: dict, message: str) -> None:
        declared = replace(project(tmp_path), **changes)
        with pytest.raises(ProjectValidationError) as caught:
            declared.validate()
        assert message in str(caught.value)
        assert caught.value.problems

    def test_duplicate_declarations_are_rejected(self, tmp_path: Path) -> None:
        declared = replace(
            project(tmp_path),
            layout=(LayoutExpectation("src/demo/app.py"), LayoutExpectation("src/demo/app.py")),
        )
        with pytest.raises(ProjectValidationError, match="layout paths must be unique"):
            declared.validate()

    @pytest.mark.parametrize("path", ["/absolute/demo.py", "../demo.py", "src\\demo.py", "C:/demo.py", "src//demo.py", "src/\x00demo.py"])
    def test_layout_paths_cannot_escape_the_project(self, tmp_path: Path, path: str) -> None:
        declared = replace(project(tmp_path), layout=(LayoutExpectation(path),))
        with pytest.raises(ProjectValidationError, match="layout path"):
            declared.validate()

    def test_generated_templates_cannot_escape_the_project(self, tmp_path: Path) -> None:
        declared = replace(project(tmp_path), generated=(GeneratedFile("src/demo/__main__.py", "../outside.j2"),))
        with pytest.raises(ProjectValidationError, match="generated template"):
            declared.validate()


class TestProjectLoader:
    def test_it_reads_existing_metadata_and_optional_declarations(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text(
            """\
[project]
name = "demo-tool"
dependencies = ["narthex"]

[project.scripts]
demo = "demo.cli:main"

[tool.narthex]
package = "demo_tool"
entry_point = "demo.cli:app"
settings = "demo.settings:Settings"
codegen = false
assets = { root = "src/demo/assets", files = ["email/welcome.txt.j2"], required = false }
layout = [
  { path = "src/demo/app.py", required = true },
  "src/demo/services.py",
]
[[tool.narthex.generated]]
path = "src/demo/__main__.py"
template = "scaffold/__main__.py.j2"
sha256 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
required = false
""",
            encoding="utf-8",
        )
        declared = load_project(tmp_path)
        assert declared is not None
        assert declared.root == tmp_path.resolve()
        assert declared.name == "demo-tool"
        assert declared.package == "demo_tool"
        assert declared.entry_point == "demo.cli:app"
        assert declared.settings is not None
        assert declared.settings.model == "demo.settings:Settings"
        assert declared.assets is not None
        assert declared.assets.files == ("email/welcome.txt.j2",)
        assert not declared.assets.required
        assert declared.layout[0].required
        assert declared.generated[0].template == "scaffold/__main__.py.j2"
        assert declared.generated[0].sha256 == "a" * 64
        assert not declared.generated[0].required
        assert declared.dependencies == ("narthex",)
        assert not declared.codegen

    def test_a_directory_without_a_manifest_has_no_project(self, tmp_path: Path) -> None:
        assert load_project(tmp_path) is None

    def test_invalid_project_values_are_validation_errors(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n[tool.narthex]\nentry_point = "bad"\n', encoding="utf-8")
        with pytest.raises(ProjectValidationError, match="entry_point"):
            load_project(tmp_path)

    def test_invalid_codegen_keeps_the_existing_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text('[tool.narthex]\ncodegen = "false"\n', encoding="utf-8")
        with pytest.raises(NarthexError, match="codegen must be true or false"):
            project_loader.read_project(tmp_path)

    def test_invalid_toml_is_an_error(self, tmp_path: Path) -> None:
        (tmp_path / "pyproject.toml").write_text("not = [valid", encoding="utf-8")
        with pytest.raises(NarthexError, match="cannot read"):
            project_loader.read_project(tmp_path)


class TestProjectAssets:
    def test_the_registry_is_a_neutral_keyed_provider(self, tmp_path: Path) -> None:
        asset = tmp_path / "src/demo/assets/email/welcome.txt.j2"
        asset.parent.mkdir(parents=True)
        asset.write_text("Hello {{ name }}", encoding="utf-8")
        declared = project(tmp_path)
        registry = declared.asset_registry()
        assert isinstance(registry, AssetProvider)
        assert registry.keys() == ("email/welcome.txt.j2",)
        assert registry["email/welcome.txt.j2"].read_text() == "Hello {{ name }}"
        assert registry.get("email/welcome.txt.j2").key == "email/welcome.txt.j2"
        with pytest.raises(KeyError, match="unknown asset"):
            registry["missing.txt"]

    def test_a_project_without_assets_has_an_empty_provider(self, tmp_path: Path) -> None:
        declared = replace(project(tmp_path), assets=None)
        assert declared.asset_registry().keys() == ()
