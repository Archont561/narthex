"""What the packaging check reads out of an archive, and what it refuses to accept."""

from __future__ import annotations

import io
import tarfile
from typing import TYPE_CHECKING

import pytest

from narthex_repo import crates_package

if TYPE_CHECKING:
    from pathlib import Path

VERSION = "0.2.0"


def _workspace(root: Path) -> None:
    """Write the workspace manifest the version is read from, and the wheel-only crate."""
    (root / "Cargo.toml").write_text(f'[workspace]\nmembers = ["crates/*"]\n\n[workspace.package]\nversion = "{VERSION}"\n', encoding="utf-8")
    wheel_only = root / "crates" / crates_package.UNPUBLISHED_CRATES[0]
    wheel_only.mkdir(parents=True)
    (wheel_only / "Cargo.toml").write_text('[package]\nname = "narthex-py"\nversion.workspace = true\npublish = false\n', encoding="utf-8")


def _archive(root: Path, crate: str, members: dict[str, str]) -> None:
    """Write the `.crate` cargo would have produced, out of the files it would carry."""
    destination = root / "target" / "package" / f"{crate}-{VERSION}.crate"
    destination.parent.mkdir(parents=True, exist_ok=True)
    inner = f"{crate}-{VERSION}"
    with tarfile.open(destination, "w:gz") as packaged:
        for name, content in members.items():
            data = content.encode("utf-8")
            entry = tarfile.TarInfo(f"{inner}/{name}")
            entry.size = len(data)
            packaged.addfile(entry, io.BytesIO(data))


def _manifest(crate: str, *, extra: str = "", version: str = VERSION) -> str:
    """The normalized manifest a packaged crate carries: no path, description and licence present."""
    return (
        f'[package]\nname = "{crate}"\nversion = "{version}"\n'
        'description = "a crate"\nlicense = "MIT"\n'
        'repository = "https://github.com/Archont561/narthex"\n\n'
        f"{extra}"
    )


def _crate(root: Path, crate: str, *, manifest: str | None = None, readme: bool = True, source: bool = True) -> None:
    """Package one crate the way a correct run does, with the asked pieces removed."""
    members = {"Cargo.toml": manifest if manifest is not None else _manifest(crate)}
    if readme:
        members["README.md"] = f"# {crate}\n"
    if source:
        members["src/lib.rs"] = "// a crate\n"
    _archive(root, crate, members)


def _all_crates(root: Path) -> None:
    for crate in crates_package.PUBLISHED_CRATES:
        _crate(root, crate)


def _succeeds(_root: Path, _crate: str) -> int:
    return 0


def _crate_manifests(root: Path) -> None:
    """The dependency shape of the real workspace, for the patch walk: a feature-gated edge and a chain."""
    shapes = {
        "narthex-core": "",
        "narthex-macros": "",
        "narthex": "[dependencies]\nnarthex-core = { workspace = true }\n\n[dependencies.narthex-macros]\nworkspace = true\noptional = true\n",
        "narthex-tools": "[dependencies]\nnarthex = { workspace = true }\n",
    }
    for crate, body in shapes.items():
        directory = root / "crates" / crate
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "Cargo.toml").write_text(f'[package]\nname = "{crate}"\n\n{body}', encoding="utf-8")


def test_four_complete_archives_and_a_refusing_wheel_crate_are_accepted(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    assert crates_package.problems(tmp_path, _succeeds) == []


def test_a_failed_packaging_run_names_its_crate(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)

    def fails_for_the_facade(root: Path, crate: str) -> int:
        return 101 if crate == "narthex" else 0

    found = crates_package.problems(tmp_path, fails_for_the_facade)
    assert found == ["narthex: cargo package failed"]


def test_an_archive_without_a_readme_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex-core", readme=False)
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == ["narthex-core: the archive carries no README.md, so its registry page would be a title and nothing else"]


def test_an_archive_without_source_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex-macros", source=False)
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == ["narthex-macros: the archive carries no Rust source"]


def test_a_path_dependency_the_archive_kept_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex-tools", manifest=_manifest("narthex-tools", extra='[dependencies.narthex]\nversion = "0.2.0"\npath = "../narthex"\n'))
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == ["narthex-tools: the archive keeps `narthex` as a path dependency, which no registry can resolve"]


def test_a_manifest_without_description_or_licence_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex", manifest='[package]\nname = "narthex"\nversion = "0.2.0"\n')
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == [
        "narthex: the archive carries no description, which crates.io requires",
        "narthex: the archive carries no license, which crates.io requires",
    ]


def test_a_version_the_tag_would_not_name_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex-macros", manifest=_manifest("narthex-macros", version="0.1.0"))
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == ["narthex-macros: the archive says version '0.1.0', the workspace '0.2.0'"]


def test_a_wheel_only_crate_that_would_be_accepted_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    wheel_only = tmp_path / "crates" / crates_package.UNPUBLISHED_CRATES[0] / "Cargo.toml"
    wheel_only.write_text('[package]\nname = "narthex-py"\nversion.workspace = true\n', encoding="utf-8")
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == ["narthex-py: publish is None; the wheel-only crate must refuse the registry"]


def test_an_archive_cargo_never_wrote_is_named(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    (tmp_path / "target" / "package" / f"narthex-core-{VERSION}.crate").unlink()
    found = crates_package.problems(tmp_path, _succeeds)
    assert found == [f"narthex-core: cargo package answered 0 but wrote no archive at target/package/narthex-core-{VERSION}.crate"]


def test_the_check_stops_loudly_without_a_workspace_version(tmp_path: Path) -> None:
    (tmp_path / "Cargo.toml").write_text('[workspace]\nmembers = ["crates/*"]\n', encoding="utf-8")
    with pytest.raises(SystemExit, match=r"no \[workspace.package\] version"):
        crates_package.problems(tmp_path, _succeeds)


def test_the_command_reports_each_problem_and_exits_non_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _workspace(tmp_path)
    _all_crates(tmp_path)
    _crate(tmp_path, "narthex-core", readme=False)
    monkeypatch.setattr(crates_package, "problems", lambda: ["narthex-core: a problem"])
    with pytest.raises(SystemExit, match=r"^1 packaging problem"):
        crates_package.main()
    assert "narthex-core: a problem" in capsys.readouterr().err


def test_the_patch_walks_the_dependency_chain_to_its_end(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _crate_manifests(tmp_path)
    assert crates_package.published_dependencies(tmp_path, "narthex-core") == ()
    assert crates_package.published_dependencies(tmp_path, "narthex") == ("narthex-core", "narthex-macros")
    # The tools crate reaches core and macros only through the facade, and the
    # facade names the macros crate only behind a feature.
    assert crates_package.published_dependencies(tmp_path, "narthex-tools") == ("narthex-core", "narthex-macros", "narthex")


def test_every_reached_crate_is_patched_at_this_tree(tmp_path: Path) -> None:
    _workspace(tmp_path)
    _crate_manifests(tmp_path)
    assert crates_package._patch_arguments(tmp_path, "narthex-core") == []
    assert crates_package._patch_arguments(tmp_path, "narthex-tools") == [
        "--config",
        'patch.crates-io.narthex-core.path="crates/narthex-core"',
        "--config",
        'patch.crates-io.narthex-macros.path="crates/narthex-macros"',
        "--config",
        'patch.crates-io.narthex.path="crates/narthex"',
    ]
