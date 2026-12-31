"""Project a static declaration onto source files and compare it with disk.

The projection is deliberately independent of the application import. It contains
only declared or conventional paths; it never requires an optional directory to
exist. Validation reports unexpected user-owned files as information, rather than
turning the projection into a closed whitelist.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from .assets import AssetRegistry
from .models import FileOwnership, GeneratedFile, LayoutExpectation, NarthexProject

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path


class LayoutIssueKind(StrEnum):
    """The three ways a projected tree can differ from disk."""

    MISSING = "missing"
    STALE = "stale"
    UNEXPECTED = "unexpected"


@dataclass(frozen=True)
class ProjectedFile:
    """One path in a layout projection."""

    path: str
    required: bool = False
    ownership: FileOwnership = FileOwnership.USER_OWNED
    generated_file: GeneratedFile | None = None
    asset_key: str | None = None
    declared: bool = True

    @property
    def optional(self) -> bool:
        """Whether absence of this path is allowed."""
        return not self.required

    @property
    def generated(self) -> bool:
        """Whether the tool owns this path."""
        return self.ownership == FileOwnership.GENERATED

    @property
    def user_owned(self) -> bool:
        """Whether the application owns this path."""
        return self.ownership == FileOwnership.USER_OWNED


@dataclass(frozen=True)
class LayoutIssue:
    """One missing, stale, or unexpected path."""

    kind: LayoutIssueKind
    path: str
    ownership: FileOwnership
    message: str

    @property
    def error(self) -> bool:
        """Whether this issue makes the projection invalid.

        Unexpected user-owned files are information; they do not make an
        otherwise valid application fail.
        """
        return self.kind in (LayoutIssueKind.MISSING, LayoutIssueKind.STALE)


@dataclass(frozen=True)
class LayoutReport:
    """The result of comparing a projection with a filesystem.

    ``strict`` is used by canonical target diagnostics.  Ordinary projections
    remain informational about unexpected files, as their public contract has
    always been; strict reports make unexpected Python modules errors too.
    """

    issues: tuple[LayoutIssue, ...]
    strict: bool = False

    @property
    def errors(self) -> tuple[LayoutIssue, ...]:
        """Issues that require correction."""
        return tuple(
            issue
            for issue in self.issues
            if issue.error or (self.strict and issue.kind == LayoutIssueKind.UNEXPECTED and _unexpected_python_error(issue.path))
        )

    @property
    def ok(self) -> bool:
        """Whether required files exist and generated files are current."""
        return not self.errors


@dataclass(frozen=True)
class LayoutProjection:
    """A deterministic collection of projected files and their scan roots."""

    files: tuple[ProjectedFile, ...]
    scan_roots: tuple[str, ...] = ()
    strict: bool = False

    @property
    def assets(self) -> tuple[ProjectedFile, ...]:
        """Projected files that carry a canonical asset key."""
        return tuple(item for item in self.files if item.asset_key is not None)

    def validate(self, root: Path, *, actual: Iterable[str] | None = None) -> LayoutReport:
        """Compare this projection with ``root`` or an explicit path iterable."""
        return validate_layout(self, root, actual=actual, strict=self.strict)


def _from_expectation(expectation: LayoutExpectation) -> ProjectedFile:
    return ProjectedFile(
        path=expectation.path,
        required=expectation.required,
        ownership=expectation.ownership,
    )


def _with_generated(existing: ProjectedFile | None, generated: GeneratedFile) -> ProjectedFile:
    if existing is None:
        return ProjectedFile(
            path=generated.path,
            required=generated.required,
            ownership=FileOwnership.GENERATED,
            generated_file=generated,
        )
    return replace(
        existing,
        required=existing.required or generated.required,
        ownership=FileOwnership.GENERATED,
        generated_file=generated,
        declared=True,
    )


def _conventional_paths(package: str, cli_separated: bool | None) -> tuple[str, ...]:
    """Optional conventional paths for flattened and cli-separated applications."""
    base = f"src/{package}"
    common = ("__init__.py", "__main__.py")
    flattened = (
        "app.py",
        "cli.py",
        "commands.py",
        "commands/__init__.py",
        "services.py",
        "services/__init__.py",
        "settings.py",
        "settings/__init__.py",
        "contracts/__init__.py",
        "adapters/__init__.py",
        "domain/__init__.py",
        "renderers.py",
        "codecs.py",
        "converters.py",
    )
    modular = (
        "cli/__init__.py",
        "cli/app.py",
        "cli/commands.py",
        "cli/commands/__init__.py",
        "cli/services.py",
        "cli/services/__init__.py",
        "cli/settings.py",
        "cli/settings/__init__.py",
        "cli/contracts/__init__.py",
        "cli/adapters/__init__.py",
        "cli/domain/__init__.py",
        "cli/renderers.py",
        "app.py",
        "services.py",
        "services/__init__.py",
        "settings.py",
        "settings/__init__.py",
        "contracts/__init__.py",
        "adapters/__init__.py",
        "domain/__init__.py",
        "renderers.py",
        "codecs.py",
        "converters.py",
    )
    names: tuple[str, ...]
    if cli_separated is False:
        names = flattened
    elif cli_separated is True:
        names = modular
    else:
        names = (*flattened, *modular)
    return tuple(dict.fromkeys(f"{base}/{name}" for name in (*common, *names)))


CANONICAL_PACKAGE_FILES = (
    "__init__.py",
    "__main__.py",
    "app.py",
    "providers.py",
    "context.py",
    "settings.py",
    "commands/__init__.py",
    "contracts/__init__.py",
    "contracts/ports.py",
    "contracts/records.py",
    "domain/__init__.py",
    "services/__init__.py",
    "adapters/__init__.py",
)

#: Package-level presentation and conversion modules are allowed, but not
#: required, in a canonical application. Small apps need not create empty
#: renderers.py, codecs.py or converters.py files just to satisfy the checker.
CANONICAL_OPTIONAL_PACKAGE_FILES = ("renderers.py", "codecs.py", "converters.py")


def _canonical_base(project: NarthexProject) -> str:
    """Choose the existing package root without changing the declared model.

    Scaffolded projects use ``src/``; small, flat applications use the package
    directory itself.  An explicit ``src/`` declaration is also a useful hint
    when a project is being checked before its files have been written.
    """
    src = project.path / "src" / project.package
    flat = project.path / project.package
    declared_src = any(item.path.startswith(f"src/{project.package}/") for item in project.layout) or any(
        item.path.startswith(f"src/{project.package}/") for item in project.generated
    )
    if flat.is_dir() and not src.is_dir() and not declared_src:
        return project.package
    return f"src/{project.package}"


def _asset_keys(project: NarthexProject, discover: bool) -> tuple[str, ...]:
    if project.assets is None:
        return ()
    if discover:
        return AssetRegistry.discover(project).keys()
    return project.assets.files


def _within(path: str, root: str) -> bool:
    return path == root or path.startswith(f"{root}/")


def project_layout(
    project: NarthexProject,
    *,
    cli_separated: bool | None = None,
    discover_assets: bool = False,
    canonical: bool = False,
) -> LayoutProjection:
    """Project explicit and conventional files without requiring optional paths.

    ``cli_separated=None`` includes both flattened and ``cli/`` alternatives as
    optional paths. Pass ``False`` or ``True`` to select one convention. Declared
    generated files are required by default; use ``GeneratedFile.required=False``
    or a layout-only expectation for an optional generated file.

    ``canonical=True`` is the strict target-diagnostic mode: it requires the
    canonical package tree and treats unexpected Python modules as errors.  The
    default remains the original optional, non-whitelisting projection.
    """
    project.validate()
    files: dict[str, ProjectedFile] = {}
    for expectation in project.layout:
        files[expectation.path] = _from_expectation(expectation)
    for generated in project.generated:
        files[generated.path] = _with_generated(files.get(generated.path), generated)
    package_root = _canonical_base(project) if canonical else f"src/{project.package}"
    if canonical:
        for name in CANONICAL_PACKAGE_FILES:
            path = f"{package_root}/{name}"
            existing = files.get(path)
            if existing is None:
                files[path] = ProjectedFile(path, required=True, declared=False)
            else:
                files[path] = replace(existing, required=True)
        for name in CANONICAL_OPTIONAL_PACKAGE_FILES:
            path = f"{package_root}/{name}"
            if path not in files:
                files[path] = ProjectedFile(path, declared=False)
    else:
        for path in _conventional_paths(project.package, cli_separated):
            if path not in files:
                files[path] = ProjectedFile(path, declared=False)

    if project.assets is not None:
        declared = project.assets.files
        for key in _asset_keys(project, discover_assets):
            path = f"{project.assets.root}/{key}"
            is_declared = key in declared
            required = project.assets.required and is_declared
            existing = files.get(path)
            if existing is None:
                files[path] = ProjectedFile(path, required=required, asset_key=key, declared=is_declared)
            else:
                files[path] = replace(
                    existing,
                    required=existing.required or required,
                    asset_key=key,
                    declared=existing.declared or is_declared,
                )

    scan_roots = [package_root]
    if project.assets is not None and not _within(project.assets.root, package_root):
        scan_roots.append(project.assets.root)
    return LayoutProjection(tuple(files.values()), tuple(scan_roots), strict=canonical)


def _file_issue(root: Path, item: ProjectedFile, actual: set[str] | None = None) -> LayoutIssue | None:
    path = root / item.path
    exists = item.path in actual if actual is not None else path.is_file()
    if not exists:
        if item.required:
            return LayoutIssue(LayoutIssueKind.MISSING, item.path, item.ownership, "required file is missing")
        return None
    generated = item.generated_file
    if generated is None:
        return None
    try:
        if generated.sha256 is not None:
            stale = hashlib.sha256(path.read_bytes()).hexdigest().lower() != generated.sha256.lower()
        elif generated.content is not None:
            stale = path.read_bytes() != generated.content.encode("utf-8")
        else:
            return None
    except (OSError, UnicodeError):
        return LayoutIssue(LayoutIssueKind.STALE, item.path, item.ownership, "generated file cannot be read")
    if stale:
        return LayoutIssue(LayoutIssueKind.STALE, item.path, item.ownership, "generated file differs from its declaration")
    return None


def _actual_paths(root: Path, scan_roots: tuple[str, ...]) -> set[str]:
    found: set[str] = set()
    for scan_root in scan_roots:
        base = root / scan_root
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_file():
                found.add(path.relative_to(root).as_posix())
    return found


def _unexpected_python_error(path: str) -> bool:
    """Whether an undeclared Python module violates the canonical tree.

    Command and implementation modules are allowed to grow below their layer;
    legacy root modules and unrelated source files are not silently accepted.
    Non-Python files remain informational so assets and documentation are not a
    closed whitelist.
    """
    if not path.endswith(".py"):
        return False
    return not any(part in {"commands", "services", "domain", "adapters"} for part in PurePosixPath(path).parts)


def validate_layout(
    projection: LayoutProjection,
    root: Path,
    *,
    actual: Iterable[str] | None = None,
    strict: bool = False,
) -> LayoutReport:
    """Return missing, stale, and unexpected findings for a projection.

    ``actual`` is an authoritative existing-file list for callers that already have
    one. Otherwise only ``projection.scan_roots`` are walked; project metadata and
    unrelated top-level files are not mistaken for source-layout violations.
    """
    expected = {item.path: item for item in projection.files}
    actual_paths = _actual_paths(root, projection.scan_roots) if actual is None else set(actual)
    issues: list[LayoutIssue] = []
    for item in projection.files:
        issue = _file_issue(root, item, actual_paths if actual is not None else None)
        if issue is not None:
            issues.append(issue)
    for path in sorted(actual_paths - expected.keys()):
        issues.append(
            LayoutIssue(
                LayoutIssueKind.UNEXPECTED,
                path,
                FileOwnership.USER_OWNED,
                "file is not declared by the project layout",
            )
        )
    return LayoutReport(tuple(issues), strict=strict or projection.strict)


__all__ = [
    "LayoutIssue",
    "LayoutIssueKind",
    "LayoutProjection",
    "LayoutReport",
    "ProjectedFile",
    "project_layout",
    "validate_layout",
]
