"""Finding the app a ``narthex`` command works on.

A *target* is ``module:attribute``, a module that holds one app, or a project
directory (the default: the working directory). A project is read from its
``pyproject.toml`` — the app behind its script entry points — and otherwise
from the usual places: ``<pkg>.cli``, ``<pkg>.core.app``, ``<pkg>.app``,
``<pkg>``, for the packages under the directory and under its ``src``.

Importing a target runs its code, which is how every Python tool that loads an
application works.
"""

from __future__ import annotations

import importlib
import inspect
import sys
import tomllib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from narthex.app import App
from narthex.core.errors import NarthexError
from narthex.core.reflect import instance_of

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path
    from types import ModuleType


@dataclass
class Project:
    """What a project directory declares about itself in ``pyproject.toml``."""

    path: Path
    scripts: dict[str, str] = field(default_factory=lambda: {})
    dependencies: list[str] = field(default_factory=lambda: [])
    codegen: bool = True

    @property
    def entry_points(self) -> list[tuple[str, str, str]]:
        """``(script, module, function)`` of every script entry point."""
        points: list[tuple[str, str, str]] = []
        for script, target in self.scripts.items():
            module, sep, function = target.partition(":")
            if sep and module and function:
                points.append((script, module, function))
        return points


def _mapping(value: Any) -> dict[str, Any]:
    """``value`` as a mapping of strings when it is a mapping, else an empty one."""
    return cast("dict[str, Any]", value) if instance_of(value, dict) else {}


def _items(value: Any) -> list[Any]:
    """``value`` as a list when it is one, else an empty one."""
    return cast("list[Any]", value) if instance_of(value, list) else []


def read_project(directory: Path) -> Project | None:
    """The project declared in ``directory/pyproject.toml``, or ``None`` when there is none."""
    pyproject = directory / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise NarthexError(f"cannot read {pyproject}: {exc}") from exc
    project = _mapping(data.get("project"))
    scripts = _mapping(project.get("scripts"))
    dependencies = _items(project.get("dependencies"))
    tools = _mapping(data.get("tool"))
    if "narthex" in tools and not instance_of(tools["narthex"], dict):
        raise NarthexError(f"{pyproject}: [tool.narthex] must be a table")
    narthex = _mapping(tools.get("narthex"))
    codegen = narthex.get("codegen", True)
    if type(codegen) is not bool:
        raise NarthexError(f"{pyproject}: [tool.narthex].codegen must be true or false")
    return Project(
        path=directory,
        scripts={str(name): str(target) for name, target in scripts.items()},
        dependencies=[str(item) for item in dependencies],
        codegen=codegen,
    )


def _packages(directory: Path) -> list[str]:
    """The import packages directly under ``directory``."""
    try:
        entries = sorted(directory.iterdir())
    except OSError:
        return []
    return [entry.name for entry in entries if entry.is_dir() and not entry.name.startswith((".", "_")) and (entry / "__init__.py").is_file()]


def _is_package(directory: Path) -> bool:
    return (directory / "__init__.py").is_file()


def _roots(directory: Path) -> list[Path]:
    """The directories to import a project from.

    A directory that is itself a package (``app/`` next to ``app/__init__.py``)
    is imported from its parent: its own sub-packages must not become top-level
    names, which would import them a second time under another name. Otherwise
    the roots are ``src`` when there is one, and the directory.
    """
    if _is_package(directory):
        return [directory.parent]
    source = directory / "src"
    return [source, directory] if source.is_dir() else [directory]


def _names(package: str, prefix: str) -> list[str]:
    """The modules a package may hold its app in, most likely first."""
    return [f"{prefix}{package}.{suffix}" if suffix else f"{prefix}{package}" for suffix in ("cli", "core.app", "app", "")]


def _prepend(directory: Path) -> None:
    """Put a project's import roots first on ``sys.path``, so that it is the one that is imported."""
    for root in reversed(_roots(directory)):
        text = str(root.resolve())
        if text in sys.path:
            sys.path.remove(text)
        sys.path.insert(0, text)


def import_module(name: str) -> ModuleType:
    """Import ``name``; a failure is reported as a narthex error, with the reason."""
    try:
        return importlib.import_module(name)
    except Exception as exc:
        raise NarthexError(
            f"cannot import {name!r}: {type(exc).__name__}: {exc}",
            hint="is it installed, or is its project directory the one you are in (--path)?",
        ) from exc


def apps_in(names: Mapping[str, Any]) -> dict[str, App[Any]]:
    """The ``App`` instances a namespace holds, by the names it binds them to."""
    found: dict[str, App[Any]] = {}
    seen: set[int] = set()
    for name, value in names.items():
        if instance_of(value, App) and id(value) not in seen:
            seen.add(id(value))
            found[name] = cast("App[Any]", value)
    return found


def root_of(found: Mapping[str, App[Any]]) -> App[Any] | None:
    """The app that no other app of the namespace mounts, when there is exactly one.

    A tool's module usually holds its root app next to the sub-apps mounted
    under it; the root is the one nothing else includes.
    """
    mounted = {id(mount.group) for app in found.values() for mount in app.declarations.mounts}
    roots = [app for app in found.values() if id(app) not in mounted]
    return roots[0] if len(roots) == 1 else None


def _root_or_none(names: Mapping[str, Any], where: str) -> App[Any] | None:
    """The one root app of a namespace; ``None`` when there is none, and an error when there are several."""
    found = apps_in(names)
    if not found:
        return None
    root = root_of(found)
    if root is None:
        raise NarthexError(
            f"{where} holds more than one root App: {', '.join(sorted(found))}",
            hint=f"pass the one you mean as {where}:<attribute>",
        )
    return root


def _is_project(target: str, directory: Path) -> bool:
    """True when ``target`` names a directory to load as a project, rather than a module to import."""
    return target in ("", ".", "..") or "/" in target or "\\" in target or directory.is_dir()


def load_app(target: str, *, path: Path) -> App[Any]:
    """The app ``target`` names; the project's import roots under ``path`` are put first on ``sys.path``."""
    directory = (path / target).resolve() if target else path.resolve()
    if _is_project(target, directory):
        return _from_project(directory)
    _prepend(path)
    module_name, sep, attribute = target.partition(":")
    module = import_module(module_name)
    if not sep:
        root = _root_or_none(vars(module), module_name)
        if root is None:
            raise NarthexError(f"{module_name} holds no App", hint=f"pass the app as {module_name}:<attribute>")
        return root
    value = getattr(module, attribute, None)
    if value is None:
        raise NarthexError(f"{module_name} has no attribute {attribute!r}")
    if not instance_of(value, App):
        raise NarthexError(f"{target} is {type(value).__name__}, not an App")
    return cast("App[Any]", value)


def _from_project(directory: Path) -> App[Any]:
    if not directory.is_dir():
        raise NarthexError(f"{directory} is not a directory")
    project = read_project(directory)
    entries = project.entry_points if project is not None else []
    if _is_package(directory):
        candidates = [name for package in _packages(directory) for name in _names(package, f"{directory.name}.")]
    else:
        candidates = [name for base in _roots(directory) for package in _packages(base) for name in _names(package, "")]
    tried = list(dict.fromkeys([module for _, module, _ in entries] + candidates))
    if not tried:
        raise NarthexError(
            f"no app found in {directory}",
            hint="pass the app as module:attribute, e.g. mytool.cli:app",
        )
    _prepend(directory)
    # A script entry point names the app: the module it is declared in, or the
    # module its function was defined in. One that cannot be imported is an error.
    for _, module_name, function in entries:
        module = import_module(module_name)
        root = _root_or_none(vars(module), module_name)
        if root is None:
            entry = getattr(module, function, None)
            if callable(entry):
                root = _root_or_none(inspect.unwrap(entry).__globals__, f"{module_name}:{function}")
        if root is not None:
            return root
    failures: list[str] = []
    for name in dict.fromkeys(candidates):
        try:
            module = import_module(name)
        except NarthexError as exc:
            failures.append(str(exc))
            continue
        root = _root_or_none(vars(module), name)
        if root is not None:
            return root
    detail = f"; {failures[0]}" if failures else ""
    raise NarthexError(
        f"no app found in {directory}: tried {', '.join(tried)}{detail}",
        hint="pass the app as module:attribute, e.g. mytool.cli:app",
    )
