"""Shared release metadata checks for the tagged publisher and artifact gate."""

from __future__ import annotations

import re
import tomllib
from typing import TYPE_CHECKING

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

DISTRIBUTIONS = ("narthex", "narthex-tools")
_REQUIRED_TOOLS_EXTRAS = frozenset({"templates", "rich", "agents"})
_STABLE_VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")


class ReleaseMetadataError(ValueError):
    """A package, workspace, or dependency version cannot be released safely."""


def _load_toml(root: Path, relative_path: str) -> dict[str, object]:
    """Read one TOML document and turn parse/IO failures into release diagnostics."""
    path = root / relative_path
    try:
        with path.open("rb") as stream:
            document = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ReleaseMetadataError(f"cannot read {relative_path}: {exc}") from exc
    return document


def _project(root: Path, distribution: str) -> tuple[dict[str, object], str]:
    """Load one distribution's PEP 621 project table and stable version."""
    relative_path = f"packages/{distribution}/pyproject.toml"
    document = _load_toml(root, relative_path)
    project = document.get("project")
    if not isinstance(project, dict) or project.get("name") != distribution:
        raise ReleaseMetadataError(f"{relative_path} must declare project.name = {distribution!r}")

    version = project.get("version")
    if not isinstance(version, str) or not _STABLE_VERSION.fullmatch(version):
        raise ReleaseMetadataError(f"{relative_path} must declare a stable MAJOR.MINOR.PATCH project.version; found {version!r}")
    try:
        Version(version)
    except InvalidVersion as exc:  # The regex is intentionally stricter, but keep the parser boundary explicit.
        raise ReleaseMetadataError(f"{relative_path} has an invalid project.version: {version!r}") from exc

    return project, version


def _check_workspace_version(root: Path, expected: str) -> None:
    """Require Pixi's workspace version to agree with the runtime distribution."""
    document = _load_toml(root, "pixi.toml")
    workspace = document.get("workspace")
    actual = workspace.get("version") if isinstance(workspace, dict) else None
    if actual != expected:
        raise ReleaseMetadataError(f"pixi.toml workspace.version={actual!r} does not match package version {expected!r}")


def _check_cargo_workspace_version(root: Path, expected: str) -> None:
    """Require the Cargo workspace to use the same release version."""
    document = _load_toml(root, "Cargo.toml")
    workspace = document.get("workspace")
    package = workspace.get("package") if isinstance(workspace, dict) else None
    actual = package.get("version") if isinstance(package, dict) else None
    if actual != expected:
        raise ReleaseMetadataError(f"Cargo.toml workspace.package.version={actual!r} does not match package version {expected!r}")


def _check_crossgrain_versions(root: Path, expected: Mapping[str, str]) -> None:
    """Require both fixed Crossgrain release units to agree with their manifests."""
    document = _load_toml(root, "crossgrain.toml")
    release = document.get("release")
    units = release.get("units") if isinstance(release, dict) else None
    if not isinstance(units, list):
        raise ReleaseMetadataError("crossgrain.toml must declare release.units for both distributions")

    actual: dict[str, object] = {}
    for unit in units:
        if isinstance(unit, dict) and unit.get("name") in DISTRIBUTIONS:
            name = unit["name"]
            if name in actual:
                raise ReleaseMetadataError(f"crossgrain.toml declares duplicate release unit {name!r}")
            actual[name] = unit.get("version")

    for distribution in DISTRIBUTIONS:
        if distribution not in actual:
            raise ReleaseMetadataError(f"crossgrain.toml is missing release unit {distribution!r}")
        if actual[distribution] != expected[distribution]:
            raise ReleaseMetadataError(
                f"crossgrain.toml release unit {distribution}={actual[distribution]!r} does not match package version {expected[distribution]!r}"
            )


def _next_compatibility_line(version: Version) -> tuple[Version, Version]:
    """Return the first compatible line and the next breaking line for the runtime."""
    if version.major == 0:
        floor = Version(f"0.{version.minor}.0")
        ceiling = Version(f"0.{version.minor + 1}.0")
    else:
        floor = Version(f"{version.major}.0.0")
        ceiling = Version(f"{version.major + 1}.0.0")
    return floor, ceiling


def _check_tools_runtime_requirement(project: Mapping[str, object], version: str) -> None:
    """Require tools to depend on the matching runtime compatibility line and extras."""
    dependencies = project.get("dependencies")
    if not isinstance(dependencies, list) or not all(isinstance(item, str) for item in dependencies):
        raise ReleaseMetadataError("packages/narthex-tools/pyproject.toml must declare PEP 508 dependencies")

    runtime_requirements: list[Requirement] = []
    for raw_requirement in dependencies:
        try:
            requirement = Requirement(raw_requirement)
        except InvalidRequirement as exc:
            raise ReleaseMetadataError(f"invalid tools dependency {raw_requirement!r}: {exc}") from exc
        if canonicalize_name(requirement.name) == canonicalize_name("narthex"):
            runtime_requirements.append(requirement)

    if len(runtime_requirements) != 1:
        raise ReleaseMetadataError("narthex-tools must declare exactly one dependency on the narthex distribution")

    requirement = runtime_requirements[0]
    if requirement.marker is not None:
        raise ReleaseMetadataError("narthex-tools must depend on narthex unconditionally")

    missing_extras = _REQUIRED_TOOLS_EXTRAS - {extra.lower() for extra in requirement.extras}
    if missing_extras:
        raise ReleaseMetadataError("narthex-tools must request the narthex extras " + ", ".join(sorted(missing_extras)))

    runtime_version = Version(version)
    if runtime_version not in requirement.specifier:
        raise ReleaseMetadataError(f"narthex-tools dependency {str(requirement)!r} does not admit runtime version {version}")

    floor, ceiling = _next_compatibility_line(runtime_version)
    lower_bound_matches = any(specifier.operator == ">=" and Version(specifier.version) == floor for specifier in requirement.specifier)
    upper_bound_matches = any(specifier.operator == "<" and Version(specifier.version) == ceiling for specifier in requirement.specifier)
    if not lower_bound_matches or not upper_bound_matches:
        raise ReleaseMetadataError(f"narthex-tools must constrain narthex to >={floor},<{ceiling} for runtime {version}; found {str(requirement)!r}")


def read_release_versions(root: Path) -> dict[str, str]:
    """Validate and return the synchronized Python, Pixi, and Cargo versions."""
    projects: dict[str, dict[str, object]] = {}
    versions: dict[str, str] = {}
    for distribution in DISTRIBUTIONS:
        project, version = _project(root, distribution)
        projects[distribution] = project
        versions[distribution] = version

    if len(set(versions.values())) != 1:
        detail = ", ".join(f"{distribution}={version}" for distribution, version in versions.items())
        raise ReleaseMetadataError(f"release distributions must share one version: {detail}")

    _check_workspace_version(root, versions["narthex"])
    _check_cargo_workspace_version(root, versions["narthex"])
    _check_crossgrain_versions(root, versions)
    _check_tools_runtime_requirement(projects["narthex-tools"], versions["narthex"])
    return versions
