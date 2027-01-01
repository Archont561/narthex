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
    suite_command,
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


def write_wheel(path: Path, distribution: str, version: str, tag: str = "py3-none-any") -> None:
    """Create a minimal wheel carrying a matching Core Metadata identity."""
    normalized = distribution.replace("-", "_")
    dist_info = f"{normalized}-{version}.dist-info"
    metadata = f"Metadata-Version: 2.1\nName: {distribution}\nVersion: {version}\n\n"
    with zipfile.ZipFile(path, "w") as wheel:
        wheel.writestr(f"{dist_info}/METADATA", metadata)
        wheel.writestr(f"{dist_info}/WHEEL", f"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: {tag}\n")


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


#: The runtime wheel is abi3 because `narthex-py` pins pyo3's `abi3-py311`; the
#: tools wheel is pure Python. The gate holds the artifacts to both.
RUNTIME_TAG = "cp311-abi3-manylinux_2_28_x86_64"
TOOLS_TAG = "py3-none-any"


def write_artifacts(dist_dir: Path, versions: dict[str, str] = VERSIONS) -> None:
    """Create both artifact formats for each release unit."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    for distribution, version in versions.items():
        normalized = distribution.replace("-", "_")
        tag = RUNTIME_TAG if distribution == "narthex" else TOOLS_TAG
        write_wheel(dist_dir / f"{normalized}-{version}-{tag}.whl", distribution, version, tag)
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
    write_wheel(dist_dir / f"narthex-0.1.0-{RUNTIME_TAG}.whl", "narthex", "0.2.0", RUNTIME_TAG)

    with pytest.raises(DistributionArtifactError, match="disagrees with embedded metadata"):
        inspect_artifacts(dist_dir, tmp_path)


def test_inspector_rejects_a_runtime_wheel_that_is_not_abi3(tmp_path: Path) -> None:
    """Task-41 AC#1: a per-interpreter runtime wheel would need one build per version."""
    write_release_root(tmp_path)
    dist_dir = tmp_path / "dist"
    write_artifacts(dist_dir)
    (dist_dir / f"narthex-0.1.0-{RUNTIME_TAG}.whl").unlink()
    write_wheel(dist_dir / "narthex-0.1.0-cp312-cp312-manylinux_2_28_x86_64.whl", "narthex", "0.1.0", "cp312-cp312-manylinux_2_28_x86_64")

    with pytest.raises(DistributionArtifactError, match="is not an abi3 wheel"):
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


def test_the_installed_suite_does_not_put_the_source_tree_on_the_path(tmp_path: Path) -> None:
    """Task-41 AC#4: the run must import the wheel, so the ini's `pythonpath` is overridden.

    ``packages/narthex/pyproject.toml`` puts ``src`` on ``sys.path`` so the suite
    runs from a bare checkout. Left in place, that setting shadows the installed
    wheel and the run would pass without the artifact working.
    """
    command = suite_command(tmp_path / "bin" / "python")

    assert command[1:3] == ["-m", "pytest"]
    assert command[command.index("-o") + 1] == "pythonpath="
    assert "tests" in command


def test_the_installed_suite_keeps_the_default_cache_off(tmp_path: Path) -> None:
    """A wheel run leaves nothing behind in the checkout, so the cache plugin is disabled."""
    assert "-p" in suite_command(tmp_path / "bin" / "python")
