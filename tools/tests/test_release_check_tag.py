"""The tagged publisher checks every version source and the runtime dependency line."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

import narthex
import narthex_tools
from narthex_repo import check_tag
from narthex_repo._lib.release import read_release_versions

if TYPE_CHECKING:
    from pathlib import Path


DEFAULT_RUNTIME_REQUIREMENT = "narthex[templates,rich,agents]>=0.1.0,<0.2.0"


def write_release_metadata(
    root: Path,
    versions: dict[str, str],
    *,
    pixi_version: str | None = None,
    cargo_version: str | None = None,
    release_versions: dict[str, str] | None = None,
    runtime_requirement: str = DEFAULT_RUNTIME_REQUIREMENT,
) -> None:
    """Write minimal release manifests for the version checker to read."""
    for distribution, version in versions.items():
        manifest = root / "packages" / distribution / "pyproject.toml"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        dependencies = f'dependencies = ["{runtime_requirement}"]\n' if distribution == "narthex-tools" else ""
        manifest.write_text(
            f'[project]\nname = "{distribution}"\nversion = "{version}"\n{dependencies}',
            encoding="utf-8",
        )

    workspace_version = pixi_version if pixi_version is not None else versions["narthex"]
    (root / "pixi.toml").write_text(f'[workspace]\nversion = "{workspace_version}"\n', encoding="utf-8")
    cargo_version = cargo_version if cargo_version is not None else versions["narthex"]
    (root / "Cargo.toml").write_text(
        f'[workspace.package]\nversion = "{cargo_version}"\n',
        encoding="utf-8",
    )

    configured_versions = release_versions if release_versions is not None else versions
    units = "\n".join(f'[[release.units]]\nname = "{distribution}"\nversion = "{version}"' for distribution, version in configured_versions.items())
    (root / "crossgrain.toml").write_text(f"[release]\n{units}\n", encoding="utf-8")


def test_release_tag_matches_all_version_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """The canonical distribution, workspace, and Crossgrain versions are the tag."""
    assert narthex.__version__ == narthex_tools.__version__
    assert read_release_versions(check_tag.ROOT) == {
        "narthex": narthex.__version__,
        "narthex-tools": narthex_tools.__version__,
    }
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", f"v{narthex.__version__}")

    check_tag.main()


def test_release_tag_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    """A release task without the event's tag fails closed."""
    monkeypatch.delenv("NARTHEX_RELEASE_TAG", raising=False)

    with pytest.raises(SystemExit, match="NARTHEX_RELEASE_TAG must be set"):
        check_tag.main()


def test_release_tag_must_equal_the_package_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """A tag for another version is rejected with the expected value."""
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.0.0")

    with pytest.raises(SystemExit, match=f"expected 'v{narthex.__version__}'"):
        check_tag.main()


def test_release_tag_must_be_stable_semver(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prerelease and non-semver tags cannot trigger this stable publisher."""
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", f"v{narthex.__version__}rc1")

    with pytest.raises(SystemExit, match="release tag must use vMAJOR.MINOR.PATCH"):
        check_tag.main()


def test_release_refuses_distributions_with_different_versions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The shared release tag cannot publish mismatched runtime and tools versions."""
    write_release_metadata(tmp_path, {"narthex": "0.1.0", "narthex-tools": "0.2.0"})
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.1.0")

    with pytest.raises(SystemExit, match="release distributions must share one version"):
        check_tag.main()


def test_release_refuses_a_stale_pixi_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The workspace version cannot lag behind the packages being published."""
    versions = {"narthex": "0.1.0", "narthex-tools": "0.1.0"}
    write_release_metadata(tmp_path, versions, pixi_version="0.0.9")
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.1.0")

    with pytest.raises(SystemExit, match="pixi.toml workspace.version"):
        check_tag.main()


def test_release_refuses_a_stale_cargo_workspace_version(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The early tagged-release check cannot let Cargo lag behind Python."""
    versions = {"narthex": "0.2.0", "narthex-tools": "0.2.0"}
    write_release_metadata(tmp_path, versions, cargo_version="0.1.0")
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.2.0")

    with pytest.raises(SystemExit, match="Cargo.toml workspace.package.version"):
        check_tag.main()


def test_release_refuses_a_stale_crossgrain_release_unit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Crossgrain's fixed release units must agree with the PEP 621 manifests."""
    versions = {"narthex": "0.1.0", "narthex-tools": "0.1.0"}
    write_release_metadata(tmp_path, versions, release_versions={"narthex": "0.1.0", "narthex-tools": "0.0.9"})
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.1.0")

    with pytest.raises(SystemExit, match="crossgrain.toml release unit narthex-tools"):
        check_tag.main()


def test_release_refuses_a_runtime_requirement_from_the_previous_line(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A tools release cannot claim compatibility with a runtime version it excludes."""
    versions = {"narthex": "0.2.0", "narthex-tools": "0.2.0"}
    write_release_metadata(tmp_path, versions)
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.2.0")

    with pytest.raises(SystemExit, match="does not admit runtime version 0.2.0"):
        check_tag.main()


def test_release_refuses_a_conditional_runtime_requirement(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The CLI cannot omit its runtime dependency on one supported interpreter."""
    versions = {"narthex": "0.1.0", "narthex-tools": "0.1.0"}
    requirement = "narthex[templates,rich,agents]>=0.1.0,<0.2.0; python_version < '3.12'"
    write_release_metadata(tmp_path, versions, runtime_requirement=requirement)
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.1.0")

    with pytest.raises(SystemExit, match="must depend on narthex unconditionally"):
        check_tag.main()


def test_release_refuses_an_unbounded_runtime_compatibility_range(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Tools must cap runtime upgrades at the next breaking compatibility line."""
    versions = {"narthex": "0.1.0", "narthex-tools": "0.1.0"}
    write_release_metadata(tmp_path, versions, runtime_requirement="narthex[templates,rich,agents]>=0.1.0,<1.0.0")
    monkeypatch.setattr(check_tag, "ROOT", tmp_path)
    monkeypatch.setenv("NARTHEX_RELEASE_TAG", "v0.1.0")

    with pytest.raises(SystemExit, match="must constrain narthex to >=0.1.0,<0.2.0"):
        check_tag.main()
