"""Project and settings diagnostics for the toolchain commands.

The static project model describes files and settings without importing the
application. The runtime application, on the other hand, owns the actual
``Settings`` service. These diagnostics keep those two views together without
moving either ownership boundary: layout is checked from the static model, and
settings are checked from both the declaration and the loaded app.
"""

from __future__ import annotations

import keyword
import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from narthex_tools.adapters.load import import_module
from narthex_tools.contracts.records import Finding, ToolError
from narthex_tools.domain.loader import load_project
from narthex_tools.domain.models import FileOwnership, NarthexProject, ProjectValidationError
from narthex_tools.domain.projection import LayoutIssueKind, project_layout

if TYPE_CHECKING:
    from pathlib import Path


def _is_settings(value: Any, settings_type: Any = None) -> bool:
    if settings_type is not None:
        return isinstance(value, settings_type)
    return all(hasattr(value, name) for name in ("model", "problems", "discover", "file_format"))


@dataclass(frozen=True)
class ProjectContext:
    """The static project at a target, or the errors that prevent reading it."""

    root: Path
    project: NarthexProject | None
    findings: tuple[Finding, ...] = ()
    name: str = ""


@dataclass
class _ConfigModel:
    """A dataclass used only to reuse the runtime config-file discovery."""


def _target_directory(target: str, path: Path) -> Path:
    """The directory a target names when it names a project, else the import root."""
    directory = (path / target).resolve() if target else path.resolve()
    if target in ("", ".", "..") or "/" in target or "\\" in target or directory.is_dir():
        return directory
    return path.resolve()


def _project_root(target: str, path: Path) -> Path:
    """Find the nearest pyproject for a target, including a src/ import root.

    A directory target is already a project boundary.  In particular, do not
    walk past it into an unrelated repository-level ``pyproject.toml`` when the
    directory is a small module-only example.  Module targets may still walk
    upwards from a ``src`` import root to find their project metadata.
    """
    target_directory = _target_directory(target, path)
    named_directory = (path / target).resolve() if target else path.resolve()
    directory_target = target in ("", ".", "..") or "/" in target or "\\" in target or named_directory.is_dir()
    if directory_target:
        if (target_directory / "pyproject.toml").is_file():
            return target_directory
        return target_directory
    for candidate in (target_directory, path.resolve()):
        current = candidate
        while True:
            if (current / "pyproject.toml").is_file():
                return current
            if current == current.parent:
                break
            current = current.parent
    return target_directory


def _project_finding(app_name: str, message: str) -> Finding:
    return Finding("project", message, (app_name, "project"), "pyproject.toml")


def _fallback_name(root: Path, target: str) -> str:
    """A useful report name even when the project declaration cannot be loaded."""
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        data = {}
    project = data.get("project") if isinstance(data, dict) else None
    name = project.get("name") if isinstance(project, dict) else None
    if isinstance(name, str):
        return name
    if target and target not in ("", ".", "..") and ":" in target:
        return target.partition(":")[0].rsplit(".", 1)[-1]
    return root.name


def load_context(target: str, path: Path, *, app_name: str | None = None) -> ProjectContext:
    """Read the static project for ``target`` without hiding declaration errors."""
    root = _project_root(target, path)
    name = app_name or _fallback_name(root, target)
    try:
        project = load_project(root)
    except ProjectValidationError as exc:
        return ProjectContext(
            root,
            None,
            tuple(_project_finding(name, problem.message) for problem in exc.problems),
            name,
        )
    except ToolError as exc:
        message = str(exc) if exc.hint is None else f"{exc}; {exc.hint}"
        return ProjectContext(root, None, (_project_finding(name, message),), name)
    return ProjectContext(root, project, name=name)


def _package_candidates(root: Path) -> list[str]:
    """Python packages visible at a project's flat or ``src`` import root."""
    found: set[str] = set()
    for base in (root / "src", root):
        try:
            entries = sorted(base.iterdir())
        except OSError:
            continue
        found.update(
            entry.name
            for entry in entries
            if entry.is_dir() and entry.name.isidentifier() and not entry.name.startswith("_") and (entry / "__init__.py").is_file()
        )
    return sorted(found)


def _import_name(value: str) -> str:
    """A conservative Python package spelling for an application name."""
    candidate = value.replace("-", "_").replace(".", "_")
    if not candidate or not candidate.isidentifier() or keyword.iskeyword(candidate):
        candidate = f"_{candidate}" if candidate else "project"
    if not candidate.isidentifier() or keyword.iskeyword(candidate):
        candidate = "project"
    return candidate


def infer_context(context: ProjectContext, *, app_name: str, target: str) -> ProjectContext:
    """Add the canonical static projection for a target without ``pyproject.toml``.

    Loading an application is deliberately done first by the caller.  Thus a
    missing module remains an import error instead of being disguised as a list
    of missing scaffold files.  Existing projects keep their declarations and
    are never replaced here.
    """
    if context.project is not None:
        return context
    root = context.root
    module = target.partition(":")[0]
    directory_target = not module or target in (".", "..") or "/" in target or "\\" in target or (root / module).is_dir()
    if directory_target and (root / "__init__.py").is_file() and root.name.isidentifier():
        root = root.parent
    candidates = _package_candidates(root)
    first = module.split(".", 1)[0] if module else ""
    inferred = _import_name(app_name)
    if first in candidates:
        package = first
    elif inferred in candidates:
        package = inferred
    elif len(candidates) == 1:
        package = candidates[0]
    elif first and (first.isidentifier() and not keyword.iskeyword(first)):
        package = first
    else:
        package = inferred
    name = app_name or context.name or root.name
    if not name or not all(character.isalnum() or character in "._-" for character in name):
        name = root.name if root.name else "project"
    project = NarthexProject(path=root.resolve(), name=name, package=package)
    return ProjectContext(root=root.resolve(), project=project, findings=context.findings, name=name)


def layout_findings(context: ProjectContext, *, app_name: str) -> list[Finding]:
    """The required, stale, and unexpected paths in the canonical projection.

    Canonical diagnostics are strict for Python modules.  Other user-owned
    assets and documentation remain informational rather than a closed whitelist.
    """
    if context.project is None:
        return []
    generated = {item.path: item for item in context.project.generated}
    findings: list[Finding] = []
    for issue in project_layout(context.project, canonical=True).validate(context.root).errors:
        if issue.kind == LayoutIssueKind.MISSING:
            if issue.ownership == FileOwnership.GENERATED:
                declaration = generated.get(issue.path)
                template = f"; restore or regenerate it from {declaration.template}" if declaration is not None else ""
                message = f"{issue.path}: required generated file is missing{template}"
            else:
                message = f"{issue.path}: required canonical file is missing"
            rule = "layout-missing"
        elif issue.kind == LayoutIssueKind.UNEXPECTED:
            message = f"{issue.path}: file is not part of the canonical Narthex layout"
            rule = "layout-unexpected"
        else:
            declaration = generated.get(issue.path)
            template = f" from {declaration.template}" if declaration is not None else ""
            message = f"{issue.path}: generated file differs from its declaration{template}; regenerate it or update the declaration"
            rule = "layout-stale"
        findings.append(Finding(rule, message, (app_name, "layout"), issue.path))
    return findings


def _model_reference(settings: Any) -> str:
    """A stable module:attribute spelling of the runtime settings model."""
    model = settings.model
    module = getattr(model, "__module__", None)
    name = getattr(model, "__qualname__", getattr(model, "__name__", settings.name))
    return f"{module}:{name}" if isinstance(module, str) and module else settings.name


def _reference_value(reference: str) -> Any:
    """Resolve a settings declaration through the same import error reporting as apps."""
    module_name, _, attribute = reference.partition(":")
    module = import_module(module_name)
    try:
        return getattr(module, attribute)
    except AttributeError:
        raise ToolError(f"{module_name} has no attribute {attribute!r}") from None


def _settings_findings(app: Any, context: ProjectContext, *, settings_type: Any = None) -> list[Finding]:
    """Validate runtime settings and, when declared, their static reference."""
    findings: list[Finding] = []
    # Read through getattr: malformed runtime declarations must remain
    # diagnostics even though App.settings is annotated as Settings | None.
    settings: Any = getattr(app, "settings", None)
    if settings is not None and not _is_settings(settings, settings_type):
        findings.append(Finding("settings", "app settings must be a Settings service", (app.name, "settings")))
        return findings
    if _is_settings(settings, settings_type):
        for problem in settings.problems():
            findings.append(Finding("settings", problem.message, (app.name, "settings"), problem.file, problem.line))

    specification = context.project.settings if context.project is not None else None
    if specification is None:
        return findings
    if settings is None:
        findings.append(
            Finding(
                "settings",
                f"project declares settings model {specification.model!r}, but the app has no Settings service; "
                "add Settings(Model) to App(...) or remove the project declaration",
                (app.name, "settings"),
                "pyproject.toml",
            )
        )
        return findings
    if specification.file_format != settings.file_format:
        findings.append(
            Finding(
                "settings",
                f"settings file_format is {specification.file_format!r} in pyproject.toml but "
                f"{settings.file_format!r} in the app; make the declarations agree",
                (app.name, "settings"),
                "pyproject.toml",
            )
        )
    try:
        declared = _reference_value(specification.model)
    except ToolError as exc:
        findings.append(
            Finding(
                "settings",
                f"settings model {specification.model!r} cannot be loaded: {exc}; "
                "use a module:attribute reference to the model used by App(settings=...)",
                (app.name, "settings"),
                "pyproject.toml",
            )
        )
        return findings
    if declared is settings or declared is settings.model or (_is_settings(declared, settings_type) and declared.model is settings.model):
        return findings
    findings.append(
        Finding(
            "settings",
            f"settings declaration {specification.model!r} does not match app settings model {_model_reference(settings)!r}; "
            "point [tool.narthex].settings at the model used by App(settings=...)",
            (app.name, "settings"),
            "pyproject.toml",
        )
    )
    return findings


def check_findings(app: Any, context: ProjectContext, *, settings_type: Any = None) -> list[Finding]:
    """All project and settings findings for ``check``."""
    return [*context.findings, *layout_findings(context, app_name=app.name), *_settings_findings(app, context, settings_type=settings_type)]


def _display_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _config_probe(app: Any, context: ProjectContext, *, settings_type: Any = None, settings_factory: Any = None) -> Any | None:
    """The runtime service, or a discovery-only probe for a static declaration."""
    if _is_settings(app.settings, settings_type):
        return app.settings
    specification = context.project.settings if context.project is not None else None
    if specification is not None:
        if settings_factory is not None:
            return settings_factory(_ConfigModel, file_format=specification.file_format)
        return None
    return None


def target_rows(target: str, app: Any, context: ProjectContext, *, settings_type: Any = None, settings_factory: Any = None) -> list[dict[str, str]]:
    """The target-aware rows appended to ``doctor``'s environment report.

    These are diagnostics, not gates. In particular, an absent optional config
    file and a missing settings service do not change the environment's exit
    status; ``check`` is the command that enforces project declarations.
    """
    rows = [{"check": "target", "found": target, "what": f"loaded app {app.name}"}]
    settings = app.settings if _is_settings(app.settings, settings_type) else None
    specification = context.project.settings if context.project is not None else None
    if settings is not None:
        problems = settings.problems()
        what = _model_reference(settings)
        if problems:
            what += "; invalid: " + "; ".join(problem.message for problem in problems)
        rows.append({"check": "settings", "found": settings.name, "what": what})
    elif app.settings is not None:
        rows.append({"check": "settings", "found": "invalid", "what": "app settings must be a Settings service"})
    elif specification is not None:
        rows.append(
            {
                "check": "settings",
                "found": "missing",
                "what": f"declared settings model {specification.model}; app has no Settings service",
            }
        )
    else:
        rows.append({"check": "settings", "found": "missing", "what": "no settings model declared"})

    probe = _config_probe(app, context, settings_type=settings_type, settings_factory=settings_factory)
    if probe is None:
        rows.append({"check": "config", "found": "not applicable", "what": "no settings model; no local config file to load"})
    else:
        try:
            discovered = probe.discover(context.root, app_name=app.name)
        except ToolError as exc:
            rows.append({"check": "config", "found": "error", "what": str(exc)})
        else:
            found = "absent" if discovered is None else _display_path(discovered, context.root)
            rows.append({"check": "config", "found": found, "what": "local config file (optional)"})

    if context.findings:
        rows.append({"check": "project", "found": "invalid", "what": "; ".join(item.message for item in context.findings)})
    return rows


def invalid_target_rows(target: str, context: ProjectContext) -> list[dict[str, str]]:
    """Target rows when a static project error prevents loading the app."""
    detail = "; ".join(item.message for item in context.findings)
    return [
        {"check": "target", "found": target, "what": f"project {context.name}"},
        {"check": "settings", "found": "invalid", "what": detail},
        {"check": "config", "found": "not applicable", "what": "the settings model is unavailable"},
        {"check": "project", "found": "invalid", "what": detail},
    ]


__all__ = ["ProjectContext", "check_findings", "invalid_target_rows", "layout_findings", "load_context", "target_rows"]
