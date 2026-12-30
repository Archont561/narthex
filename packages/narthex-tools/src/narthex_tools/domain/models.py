"""Static project declarations owned by ``narthex-tools``.

The model describes a project without importing its application. It is deliberately
separate from ``narthex.App``: the runtime owns command declarations and execution,
while this module owns project metadata, layout expectations, and generated files.
"""

from __future__ import annotations

import keyword
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import TYPE_CHECKING

from narthex_tools.contracts.records import GeneratedFile, Problem, ToolError, valid_name

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .assets import AssetRegistry


class FileOwnership(StrEnum):
    """Who may change a projected file."""

    GENERATED = "generated"
    USER_OWNED = "user-owned"


@dataclass(frozen=True)
class SettingsSpec:
    """A reference to an application settings model."""

    model: str
    file_format: str = "toml"


@dataclass(frozen=True)
class LayoutExpectation:
    """One expected project path, without prescribing a closed directory tree."""

    path: str
    required: bool = False
    generated: bool = False

    @property
    def ownership(self) -> FileOwnership:
        """Generated declarations are tool-owned; other expectations are user-owned."""
        return FileOwnership.GENERATED if self.generated else FileOwnership.USER_OWNED


@dataclass(frozen=True)
class AssetSpec:
    """A project asset root and the canonical keys declared by the project."""

    root: str
    files: tuple[str, ...] = ()
    required: bool = True


class ProjectValidationError(ToolError):
    """One or more invalid declarations in a ``NarthexProject``."""

    def __init__(self, problems: Sequence[Problem]) -> None:
        self.problems = tuple(problems)
        detail = "\n".join(f"  - {problem.message}" for problem in self.problems)
        super().__init__("invalid Narthex project:\n" + detail)


def _relative_path(value: object) -> bool:
    """Whether ``value`` is a safe, relative POSIX project path."""
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        return False
    path = PurePosixPath(value)
    windows = PureWindowsPath(value)
    return (
        not path.is_absolute() and not windows.drive and not windows.is_absolute() and all(part not in ("", ".", "..") for part in value.split("/"))
    )


def _target(value: object) -> bool:
    """Whether ``value`` is a ``module:attribute`` Python reference."""
    if not isinstance(value, str):
        return False
    module, separator, attribute = value.partition(":")
    if not separator or not module or not attribute:
        return False
    parts = [*module.split("."), attribute]
    return all(part.isidentifier() and not keyword.iskeyword(part) for part in parts)


def _sha256(value: object) -> bool:
    """Whether ``value`` is a hexadecimal SHA-256 digest."""
    return isinstance(value, str) and len(value) == 64 and all(character in "0123456789abcdefABCDEF" for character in value)


def _unique(values: Sequence[object]) -> bool:
    """Whether all hashable values in ``values`` are distinct."""
    try:
        return len(values) == len(set(values))
    except TypeError:
        return False


def _validate_identity(path: object, name: object, package: object, entry_point: object, codegen: object) -> tuple[Problem, ...]:
    """Validate the values that identify and load a project."""
    found: list[Problem] = []
    if not isinstance(path, Path):
        found.append(Problem("project root must be a pathlib.Path"))
    if not isinstance(name, str) or not valid_name(name):
        found.append(Problem("project name must be a valid Narthex name"))
    if not isinstance(package, str) or not package.isidentifier() or keyword.iskeyword(package):
        found.append(Problem("package must be a valid Python identifier"))
    if entry_point is not None and not _target(entry_point):
        found.append(Problem("entry_point must be a module:attribute reference"))
    if not isinstance(codegen, bool):
        found.append(Problem("codegen must be true or false"))
    return tuple(found)


def _validate_settings(settings: object) -> tuple[Problem, ...]:
    """Validate the optional settings declaration."""
    found: list[Problem] = []
    if isinstance(settings, SettingsSpec):
        if not _target(settings.model):
            found.append(Problem("settings.model must be a module:attribute reference"))
        if settings.file_format not in ("toml", "yaml", "yml"):
            found.append(Problem("settings.file_format must be 'toml', 'yaml', or 'yml'"))
    elif settings is not None:
        found.append(Problem("settings must be a SettingsSpec"))
    return tuple(found)


def _validate_layout(layout: object) -> tuple[Problem, ...]:
    """Validate layout entries without requiring any of them to exist."""
    found: list[Problem] = []
    if not isinstance(layout, (list, tuple)):
        return (Problem("layout must be a sequence of LayoutExpectation values"),)
    paths: list[object] = []
    for item in layout:
        if isinstance(item, LayoutExpectation):
            if _relative_path(item.path):
                paths.append(item.path)
            else:
                found.append(Problem(f"layout path must be a safe relative path: {item.path!r}"))
            required: object = item.required
            generated: object = item.generated
            if not isinstance(required, bool) or not isinstance(generated, bool):
                found.append(Problem(f"layout flags for {item.path!r} must be true or false"))
        else:
            found.append(Problem("layout entries must be LayoutExpectation values"))
    if not _unique(paths):
        found.append(Problem("layout paths must be unique"))
    return tuple(found)


def _validate_generated(generated: object) -> tuple[Problem, ...]:
    """Validate generated-file declarations and their overwrite policies."""
    found: list[Problem] = []
    if not isinstance(generated, (list, tuple)):
        return (Problem("generated must be a sequence of GeneratedFile values"),)
    paths: list[object] = []
    for item in generated:
        if not isinstance(item, GeneratedFile):
            found.append(Problem("generated entries must be GeneratedFile values"))
            continue
        if _relative_path(item.path):
            paths.append(item.path)
        else:
            found.append(Problem(f"generated path must be a safe relative path: {item.path!r}"))
        template: object = item.template
        overwrite: object = item.overwrite
        content: object = item.content
        sha256: object = item.sha256
        required: object = item.required
        if not isinstance(template, str) or not template:
            found.append(Problem(f"generated template for {item.path!r} must be a non-empty string"))
        elif not _relative_path(template):
            found.append(Problem(f"generated template for {item.path!r} must be a safe relative path"))
        if overwrite not in ("protect", "force"):
            found.append(Problem(f"generated overwrite for {item.path!r} must be 'protect' or 'force'"))
        if content is not None and not isinstance(content, str):
            found.append(Problem(f"generated content for {item.path!r} must be a string"))
        if sha256 is not None and not _sha256(sha256):
            found.append(Problem(f"generated sha256 for {item.path!r} must be a hexadecimal SHA-256 digest"))
        if not isinstance(required, bool):
            found.append(Problem(f"generated required flag for {item.path!r} must be true or false"))
    if not _unique(paths):
        found.append(Problem("generated paths must be unique"))
    return tuple(found)


def _validate_assets(assets: object) -> tuple[Problem, ...]:
    """Validate the declared asset root and canonical keys."""
    found: list[Problem] = []
    if isinstance(assets, AssetSpec):
        if not _relative_path(assets.root):
            found.append(Problem("assets.root must be a safe relative path"))
        required: object = assets.required
        if not isinstance(required, bool):
            found.append(Problem("assets.required must be true or false"))
        files: object = assets.files
        if isinstance(files, (list, tuple)):
            keys: list[object] = []
            for key in files:
                if _relative_path(key):
                    keys.append(key)
                else:
                    found.append(Problem(f"asset key must be a safe relative path: {key!r}"))
            if not _unique(keys):
                found.append(Problem("asset keys must be unique"))
        else:
            found.append(Problem("assets.files must be a sequence of relative paths"))
    elif assets is not None:
        found.append(Problem("assets must be an AssetSpec"))
    return tuple(found)


def _validate_scripts(scripts: object) -> tuple[Problem, ...]:
    """Validate script names and their module:attribute targets."""
    found: list[Problem] = []
    if isinstance(scripts, Mapping):
        for script, target in scripts.items():
            if not isinstance(script, str) or not valid_name(script):
                found.append(Problem(f"script name is invalid: {script!r}"))
            if not _target(target):
                found.append(Problem(f"script target for {script!r} must be a module:attribute reference"))
    else:
        found.append(Problem("scripts must be a mapping"))
    return tuple(found)


def _validate_dependencies(dependencies: object) -> tuple[Problem, ...]:
    """Validate the declared dependency strings."""
    found: list[Problem] = []
    if isinstance(dependencies, (list, tuple)):
        for dependency in dependencies:
            if not isinstance(dependency, str) or not dependency:
                found.append(Problem("dependencies must contain non-empty strings"))
    else:
        found.append(Problem("dependencies must be a sequence of strings"))
    return tuple(found)


@dataclass(frozen=True)
class NarthexProject:
    """A static description of a CLI project owned by ``narthex-tools``.

    ``path`` is the project root and ``package`` is its import package. The
    optional declarations describe the entry point, settings, expected layout,
    generated files, and assets. None of them requires a ``project/`` directory
    in the generated application.
    """

    path: Path
    name: str
    package: str
    entry_point: str | None = None
    settings: SettingsSpec | None = None
    layout: tuple[LayoutExpectation, ...] = ()
    generated: tuple[GeneratedFile, ...] = ()
    assets: AssetSpec | None = None
    scripts: Mapping[str, str] = field(default_factory=dict)
    dependencies: tuple[str, ...] = ()
    codegen: bool = True

    def __post_init__(self) -> None:
        """Normalize collection inputs while leaving invalid values for validation."""
        from collections.abc import Mapping as MappingABC

        if isinstance(self.scripts, MappingABC):
            object.__setattr__(self, "scripts", MappingProxyType(dict(self.scripts)))
        if isinstance(self.dependencies, (list, tuple)):
            object.__setattr__(self, "dependencies", tuple(self.dependencies))
        if isinstance(self.layout, (list, tuple)):
            object.__setattr__(self, "layout", tuple(self.layout))
        if isinstance(self.generated, (list, tuple)):
            object.__setattr__(self, "generated", tuple(self.generated))
        if isinstance(self.assets, AssetSpec) and isinstance(self.assets.files, (list, tuple)):
            object.__setattr__(self.assets, "files", tuple(self.assets.files))

    @property
    def root(self) -> Path:
        """The project root; an explicit alias for ``path``."""
        return self.path

    @property
    def entry_points(self) -> list[tuple[str, str, str]]:
        """The ``(script, module, function)`` entries declared by the project."""
        scripts: object = self.scripts
        if not isinstance(scripts, Mapping):
            return []
        points: list[tuple[str, str, str]] = []
        for script, target in scripts.items():
            if not isinstance(script, str) or not isinstance(target, str):
                continue
            module, separator, attribute = target.partition(":")
            if separator and module and attribute:
                points.append((script, module, attribute))
        return points

    def asset_registry(self) -> AssetRegistry:
        """Build the keyed asset provider for this project without scanning the tree."""
        from .assets import AssetRegistry

        return AssetRegistry.from_project(self)

    def discover_assets(self) -> AssetRegistry:
        """Build a registry after explicitly discovering files below the asset root."""
        from .assets import AssetRegistry

        return AssetRegistry.discover(self)

    def problems(self) -> tuple[Problem, ...]:
        """Return every invalid declaration instead of stopping at the first one.

        The helpers accept ``object`` deliberately: malformed runtime values must
        become diagnostics rather than assumptions based on dataclass annotations.
        """
        return (
            *_validate_identity(self.path, self.name, self.package, self.entry_point, self.codegen),
            *_validate_settings(self.settings),
            *_validate_layout(self.layout),
            *_validate_generated(self.generated),
            *_validate_assets(self.assets),
            *_validate_scripts(self.scripts),
            *_validate_dependencies(self.dependencies),
        )

    def validate(self) -> None:
        """Raise ``ProjectValidationError`` when any declaration is invalid."""
        problems = self.problems()
        if problems:
            raise ProjectValidationError(problems)


__all__ = [
    "AssetSpec",
    "FileOwnership",
    "GeneratedFile",
    "LayoutExpectation",
    "NarthexProject",
    "ProjectValidationError",
    "SettingsSpec",
]
