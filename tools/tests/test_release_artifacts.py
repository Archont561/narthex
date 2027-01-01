"""The release artifact gate checks filenames and embedded package metadata."""

from __future__ import annotations

import tarfile
import zipfile
from io import BytesIO
from typing import TYPE_CHECKING

import pytest

from narthex_repo.check_distributions import (
    DistributionArtifactError,
    _check_release_platform,
    inspect_artifacts,
)

if TYPE_CHECKING:
    from pathlib import Path


VERSIONS = {"narthex": "0.1.0", "narthex-tools": "0.1.0"}


def write_release_root(root: Path) -> None:
    """Write the root version sources required by the artifact inspector."""
    (root / "pixi.toml").write_text('[workspace]\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "Cargo.toml").write_text('[workspace.package]\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "crossgrain.toml").write_text(
        '[release]\n[[release.units]]\nname = "narthex"\nversion = "0.1.0"\n[[release.units]]\nname = "narthex-tools"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    for distribution in VERSIONS:
        dependencies = 'dependencies = ["narthex[templates,rich,agents]>=0.1.0,<0.2.0"]\n' if distribution == "narthex-tools" else ""
        project = f'[project]\nname = "{distribution}"\nversion = "0.1.0"\n{dependencies}'
        manifest = root / "packages" / distribution / "pyproject.toml"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(project, encoding="utf-8")


def write_wheel(path: Path, distribution: str, version: str) -> None:
    """Create a minimal wheel carrying a matching Core Metadata identity."""
    normalized = distribution.replace("-", "_")
    dist_info = f"{normalized}-{version}.dist-info"
    metadata = f"Metadata-Version: 2.1\nName: {distribution}\nVersion: {version}\n\n"
    with zipfile.ZipFile(path, "w") as wheel:
        wheel.writestr(f"{dist_info}/METADATA", metadata)
        wheel.writestr(f"{dist_info}/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")


def write_sdist(path: Path, distribution: str, version: str) -> None:
    """Create a minimal sdist with matching PKG-INFO and PEP 621 metadata."""
    normalized = distribution.replace("-", "_")
    root = f"{normalized}-{version}"
    metadata = f"Metadata-Version: 2.1\nName: {distribution}\nVersion: {version}\n\n".encode()
    project = f'[project]\nname = "{distribution}"\nversion = "{version}"\n'.encode()
    with tarfile.open(path, "w:gz") as source:
        for filename, content in (("PKG-INFO", metadata), ("pyproject.toml", project)):
            info = tarfile.TarInfo(f"{root}/{filename}")
            info.size = len(content)
            source.addfile(info, BytesIO(content))


def write_artifacts(dist_dir: Path, versions: dict[str, str] = VERSIONS) -> None:
    """Create both artifact formats for each release unit."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    for distribution, version in versions.items():
        normalized = distribution.replace("-", "_")
        write_wheel(dist_dir / f"{normalized}-{version}-py3-none-any.whl", distribution, version)
        write_sdist(dist_dir / f"{normalized}-{version}.tar.gz", distribution, version)


def test_inspector_accepts_four_matching_artifacts(tmp_path: Path) -> None:
    """Each distribution must have exactly one wheel and one source archive."""
    write_release_root(tmp_path)
    dist_dir = tmp_path / "dist"
    write_artifacts(dist_dir)

    artifacts = inspect_artifacts(dist_dir, tmp_path)

    assert set(artifacts) == {"narthex", "narthex-tools"}
    assert all(set(formats) == {"wheel", "sdist"} for formats in artifacts.values())


def test_inspector_rejects_a_missing_distribution_format(tmp_path: Path) -> None:
    """A release cannot silently omit one of the four files."""
    write_release_root(tmp_path)
    dist_dir = tmp_path / "dist"
    write_artifacts(dist_dir)
    (dist_dir / "narthex_tools-0.1.0.tar.gz").unlink()

    with pytest.raises(DistributionArtifactError, match="expected exactly four distribution files"):
        inspect_artifacts(dist_dir, tmp_path)


def test_inspector_rejects_embedded_metadata_that_disagrees_with_filename(tmp_path: Path) -> None:
    """A correctly named file cannot hide metadata for another release version."""
    write_release_root(tmp_path)
    dist_dir = tmp_path / "dist"
    write_artifacts(dist_dir)
    write_wheel(dist_dir / "narthex-0.1.0-py3-none-any.whl", "narthex", "0.2.0")

    with pytest.raises(DistributionArtifactError, match="disagrees with embedded metadata"):
        inspect_artifacts(dist_dir, tmp_path)


def test_platform_scope_accepts_linux(tmp_path: Path) -> None:
    """The Linux-only release scope is accepted when linux-64 is listed."""
    write_release_root(tmp_path)
    (tmp_path / "pixi.toml").write_text(
        '[workspace]\nversion = "0.1.0"\nplatforms = ["linux-64"]\n',
        encoding="utf-8",
    )

    _check_release_platform(tmp_path)


def test_platform_scope_rejects_a_non_linux_platform_set(tmp_path: Path) -> None:
    """A platform set without linux-64 fails the Linux-only release scope."""
    write_release_root(tmp_path)
    (tmp_path / "pixi.toml").write_text(
        '[workspace]\nversion = "0.1.0"\nplatforms = ["osx-64", "win-64"]\n',
        encoding="utf-8",
    )

    with pytest.raises(DistributionArtifactError, match="Linux-only"):
        _check_release_platform(tmp_path)
