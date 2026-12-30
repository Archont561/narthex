"""Source-layout projection, validation, and explicit project asset discovery."""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

import pytest

from narthex_tools.domain import (
    AssetSpec,
    FileOwnership,
    GeneratedFile,
    LayoutExpectation,
    LayoutIssueKind,
    NarthexProject,
    project_layout,
)

if TYPE_CHECKING:
    from pathlib import Path


GENERATED_PATH = "src/demo_tool/__main__.py"
GENERATED_TEXT = "# narthex:generated\nfrom .cli import main\n"
GENERATED_HASH = hashlib.sha256(GENERATED_TEXT.encode("utf-8")).hexdigest()


def write(root: Path, relative: str, text: str = "content\n") -> Path:
    """Write one test file and return its path."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def project(path: Path, **changes: object) -> NarthexProject:
    """A minimal static project; tests add only the declarations they exercise."""
    values = {"path": path, "name": "demo-tool", "package": "demo_tool"}
    values.update(changes)
    return NarthexProject(**values)  # type: ignore[arg-type]


class TestLayoutProjection:
    @pytest.mark.parametrize(
        "cli_separated, required_path",
        [(False, "src/demo_tool/app.py"), (True, "src/demo_tool/cli/app.py")],
    )
    def test_flattened_and_cli_layouts_do_not_require_optional_directories(
        self, tmp_path: Path, cli_separated: bool, required_path: str
    ) -> None:
        declared = project(tmp_path, layout=(LayoutExpectation(required_path, required=True),))
        write(tmp_path, required_path)

        projection = project_layout(declared, cli_separated=cli_separated)

        assert projection.validate(tmp_path).ok
        optional = next(item for item in projection.files if item.path.endswith("settings.py"))
        assert optional.optional
        assert optional.user_owned

    def test_an_empty_project_does_not_require_any_conventional_directory(self, tmp_path: Path) -> None:
        projection = project_layout(project(tmp_path))

        assert projection.validate(tmp_path).ok
        assert all(item.optional for item in projection.files)

    def test_a_missing_required_user_file_is_an_error(self, tmp_path: Path) -> None:
        declared = project(tmp_path, layout=(LayoutExpectation("src/demo_tool/app.py", required=True),))

        report = project_layout(declared).validate(tmp_path)

        assert not report.ok
        assert [(issue.kind, issue.path, issue.ownership) for issue in report.errors] == [
            (LayoutIssueKind.MISSING, "src/demo_tool/app.py", FileOwnership.USER_OWNED)
        ]

    @pytest.mark.parametrize(
        "declaration",
        [
            GeneratedFile(GENERATED_PATH, "scaffold/__main__.py.j2", content=GENERATED_TEXT),
            GeneratedFile(GENERATED_PATH, "scaffold/__main__.py.j2", sha256=GENERATED_HASH),
        ],
    )
    def test_stale_generated_content_is_an_error(self, tmp_path: Path, declaration: GeneratedFile) -> None:
        declared = project(tmp_path, generated=(declaration,))
        write(tmp_path, GENERATED_PATH, "user edit\n")

        report = project_layout(declared).validate(tmp_path)

        assert [(issue.kind, issue.path) for issue in report.errors] == [(LayoutIssueKind.STALE, GENERATED_PATH)]
        write(tmp_path, GENERATED_PATH, GENERATED_TEXT)
        assert project_layout(declared).validate(tmp_path).ok

    def test_a_required_generated_file_can_be_missing(self, tmp_path: Path) -> None:
        declaration = GeneratedFile(GENERATED_PATH, "scaffold/__main__.py.j2", sha256=GENERATED_HASH)
        declared = project(tmp_path, generated=(declaration,))

        report = project_layout(declared).validate(tmp_path)

        assert [(issue.kind, issue.path, issue.ownership) for issue in report.errors] == [
            (LayoutIssueKind.MISSING, GENERATED_PATH, FileOwnership.GENERATED)
        ]

    def test_an_optional_generated_declaration_may_be_absent(self, tmp_path: Path) -> None:
        declaration = GeneratedFile(GENERATED_PATH, "scaffold/__main__.py.j2", required=False)
        declared = project(tmp_path, generated=(declaration,))

        assert project_layout(declared).validate(tmp_path).ok

    def test_unexpected_user_files_are_information_not_a_whitelist(self, tmp_path: Path) -> None:
        write(tmp_path, "src/demo_tool/extra.py")
        write(tmp_path, "project/notes.py")
        write(tmp_path, "pyproject.toml", "[project]\nname = 'demo-tool'\n")

        report = project_layout(project(tmp_path)).validate(tmp_path)

        assert report.ok
        assert [(issue.kind, issue.path, issue.ownership) for issue in report.issues] == [
            (LayoutIssueKind.UNEXPECTED, "src/demo_tool/extra.py", FileOwnership.USER_OWNED)
        ]
        assert not report.errors

    def test_an_explicit_actual_list_is_authoritative(self, tmp_path: Path) -> None:
        declared = project(tmp_path, layout=(LayoutExpectation("src/demo_tool/app.py", required=True),))
        write(tmp_path, "src/demo_tool/app.py")
        projection = project_layout(declared)

        assert [issue.kind for issue in projection.validate(tmp_path, actual=[]).errors] == [LayoutIssueKind.MISSING]
        report = projection.validate(tmp_path, actual=["src/demo_tool/app.py", "src/demo_tool/extra.py"])
        assert report.ok
        assert [issue.kind for issue in report.issues] == [LayoutIssueKind.UNEXPECTED]

    def test_optional_template_files_are_user_owned(self, tmp_path: Path) -> None:
        declared = project(tmp_path, layout=(LayoutExpectation("src/demo_tool/templates/email.j2"),))

        item = next(item for item in project_layout(declared).files if item.path.endswith("email.j2"))
        assert item.optional
        assert item.user_owned
        assert project_layout(declared).validate(tmp_path).ok

    def test_explicit_layout_generated_and_user_ownership_stay_distinct(self, tmp_path: Path) -> None:
        declared = project(
            tmp_path,
            layout=(
                LayoutExpectation("src/demo_tool/app.py", required=True),
                LayoutExpectation("src/demo_tool/optional.py"),
                LayoutExpectation("src/demo_tool/generated.py", generated=True),
            ),
        )

        files = {item.path: item for item in project_layout(declared).files}

        assert files["src/demo_tool/app.py"].required
        assert files["src/demo_tool/app.py"].user_owned
        assert files["src/demo_tool/optional.py"].optional
        assert files["src/demo_tool/generated.py"].generated
        assert not files["src/demo_tool/generated.py"].required


class TestProjectAssets:
    def test_static_keys_are_stable_and_discovery_adds_sorted_posix_keys(self, tmp_path: Path) -> None:
        declared = project(tmp_path, assets=AssetSpec("assets", ("declared.txt",)))
        write(tmp_path, "assets/declared.txt")
        write(tmp_path, "assets/z.txt")
        write(tmp_path, "assets/nested/a.txt")

        assert declared.asset_registry().keys() == ("declared.txt",)
        assert declared.discover_assets().keys() == ("declared.txt", "nested/a.txt", "z.txt")

        projection = project_layout(declared, discover_assets=True)
        assert tuple(item.asset_key for item in projection.assets) == ("declared.txt", "nested/a.txt", "z.txt")
        assert all(item.user_owned for item in projection.assets)
        assert projection.validate(tmp_path).ok

    @pytest.mark.parametrize("required", [True, False])
    def test_an_asset_root_itself_is_optional(self, tmp_path: Path, required: bool) -> None:
        declared = project(tmp_path, assets=AssetSpec("assets", required=required))

        assert project_layout(declared).validate(tmp_path).ok

    @pytest.mark.parametrize("required, ok", [(True, False), (False, True)])
    def test_requiredness_applies_to_declared_asset_files(self, tmp_path: Path, required: bool, ok: bool) -> None:
        declared = project(tmp_path, assets=AssetSpec("assets", ("missing.txt",), required=required))

        report = project_layout(declared).validate(tmp_path)

        assert report.ok is ok
        if not ok:
            assert [(issue.kind, issue.path) for issue in report.errors] == [
                (LayoutIssueKind.MISSING, "assets/missing.txt")
            ]

    def test_generated_and_user_owned_assets_have_distinct_ownership(self, tmp_path: Path) -> None:
        generated = GeneratedFile("assets/generated.txt", "scaffold/asset.txt.j2", content="generated\n")
        declared = project(
            tmp_path,
            generated=(generated,),
            assets=AssetSpec("assets", ("declared.txt",)),
        )
        write(tmp_path, "assets/generated.txt", "generated\n")
        write(tmp_path, "assets/declared.txt")

        files = {item.path: item for item in project_layout(declared).files}

        assert files["assets/generated.txt"].generated
        assert files["assets/declared.txt"].user_owned
        assert files["assets/declared.txt"].asset_key == "declared.txt"


def test_no_tool_specific_application_directory_is_mandatory(tmp_path: Path) -> None:
    projection = project_layout(project(tmp_path))
    forbidden = {"clientgen", "command_groups", "templates", "project"}

    assert not any(forbidden.intersection(PurePosixPath(item.path).parts) for item in projection.files)
    assert projection.validate(tmp_path).ok
