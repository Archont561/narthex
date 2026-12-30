"""Load a static ``NarthexProject`` from a project's ``pyproject.toml``."""

from __future__ import annotations

import keyword
import re
import tomllib
from typing import TYPE_CHECKING, Any

from narthex.core.errors import NarthexError
from narthex.core.problems import Problem
from narthex.core.vocabulary import valid_name

from .models import AssetSpec, GeneratedFile, LayoutExpectation, NarthexProject, ProjectValidationError, SettingsSpec

if TYPE_CHECKING:
    from pathlib import Path


def _error(message: str) -> ProjectValidationError:
    return ProjectValidationError([Problem(message)])


def _table(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _error(f"{label} must be a table")
    return value


def _array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise _error(f"{label} must be an array")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise _error(f"{label} must be a string")
    return value


def _boolean(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise _error(f"{label} must be true or false")
    return value


def _optional_text(value: Any, label: str) -> str | None:
    return None if value is None else _text(value, label)


def _settings(value: Any) -> SettingsSpec | None:
    if value is None:
        return None
    if isinstance(value, str):
        return SettingsSpec(model=value)
    data = _table(value, "tool.narthex.settings")
    return SettingsSpec(
        model=_text(data.get("model", ""), "tool.narthex.settings.model"),
        file_format=_text(data.get("file_format", "toml"), "tool.narthex.settings.file_format"),
    )


def _assets(value: Any) -> AssetSpec | None:
    if value is None:
        return None
    if isinstance(value, str):
        return AssetSpec(root=value)
    data = _table(value, "tool.narthex.assets")
    root = _text(data.get("root", "assets"), "tool.narthex.assets.root")
    files = _array(data.get("files", []), "tool.narthex.assets.files")
    required = _boolean(data.get("required", True), "tool.narthex.assets.required")
    return AssetSpec(root=root, files=tuple(_text(item, "tool.narthex.assets.files") for item in files), required=required)


def _layout(value: Any) -> tuple[LayoutExpectation, ...]:
    entries = _array(value, "tool.narthex.layout")
    found: list[LayoutExpectation] = []
    for item in entries:
        if isinstance(item, str):
            found.append(LayoutExpectation(path=item))
            continue
        data = _table(item, "tool.narthex.layout entries")
        found.append(
            LayoutExpectation(
                path=_text(data.get("path", ""), "tool.narthex.layout.path"),
                required=_boolean(data.get("required", False), "tool.narthex.layout.required"),
                generated=_boolean(data.get("generated", False), "tool.narthex.layout.generated"),
            )
        )
    return tuple(found)


def _generated(value: Any) -> tuple[GeneratedFile, ...]:
    entries = _array(value, "tool.narthex.generated")
    found: list[GeneratedFile] = []
    for item in entries:
        data = _table(item, "tool.narthex.generated entries")
        found.append(
            GeneratedFile(
                path=_text(data.get("path", ""), "tool.narthex.generated.path"),
                template=_text(data.get("template", ""), "tool.narthex.generated.template"),
                overwrite=_text(data.get("overwrite", "protect"), "tool.narthex.generated.overwrite"),
                content=_optional_text(data.get("content"), "tool.narthex.generated.content"),
                sha256=_optional_text(data.get("sha256"), "tool.narthex.generated.sha256"),
                required=_boolean(data.get("required", True), "tool.narthex.generated.required"),
            )
        )
    return tuple(found)


def _default_package(name: str) -> str:
    """Derive a conventional import name without requiring a package declaration."""
    candidate = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if not candidate or not candidate.isidentifier() or keyword.iskeyword(candidate):
        candidate = f"_{candidate}"
    return candidate if candidate.isidentifier() and not keyword.iskeyword(candidate) else "project"


def load_project(directory: Path) -> NarthexProject | None:
    """Read and validate a project, or return ``None`` without a ``pyproject.toml``."""
    directory = directory.resolve()
    if not directory.is_dir():
        raise NarthexError(f"{directory} is not a directory")
    pyproject = directory / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise NarthexError(f"cannot read {pyproject}: {exc}") from exc

    project_data = _table(data.get("project", {}), "project")
    tools = _table(data.get("tool", {}), "tool")
    narthex = tools.get("narthex", {})
    if not isinstance(narthex, dict):
        raise NarthexError(f"{pyproject}: [tool.narthex] must be a table")
    codegen = narthex.get("codegen", True)
    if type(codegen) is not bool:
        raise NarthexError(f"{pyproject}: [tool.narthex].codegen must be true or false")

    # Older CLI callers could discover an app from a manifest containing only
    # [tool.narthex]. Keep that case usable, while validating a declared name.
    name = directory.name if valid_name(directory.name) else "project"
    if "name" in project_data:
        name = _text(project_data["name"], "project.name")
    raw_scripts = _table(project_data.get("scripts", {}), "project.scripts")
    scripts = {_text(script, "project.scripts names"): _text(target, f"project.scripts.{script}") for script, target in raw_scripts.items()}
    dependencies = tuple(_text(item, "project.dependencies") for item in _array(project_data.get("dependencies", []), "project.dependencies"))
    raw_package = narthex.get("package")
    package = _default_package(name) if raw_package is None else _text(raw_package, "tool.narthex.package")
    raw_entry_point = narthex.get("entry_point")
    entry_point = None if raw_entry_point is None else _text(raw_entry_point, "tool.narthex.entry_point")

    project = NarthexProject(
        path=directory,
        name=name,
        package=package,
        entry_point=entry_point,
        settings=_settings(narthex.get("settings")),
        layout=_layout(narthex.get("layout", [])),
        generated=_generated(narthex.get("generated", [])),
        assets=_assets(narthex.get("assets")),
        scripts=scripts,
        dependencies=dependencies,
        codegen=codegen,
    )
    project.validate()
    return project


def read_project(directory: Path) -> NarthexProject | None:
    """Compatibility spelling for callers that read rather than load a project."""
    return load_project(directory)


__all__ = ["load_project", "read_project"]
