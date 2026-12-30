"""Project and settings diagnostics for the toolchain commands.

The static project model describes files and settings without importing the
application. The runtime application, on the other hand, owns the actual
``Settings`` service. These diagnostics keep those two views together without
moving either ownership boundary: layout is checked from the static model, and
settings are checked from both the declaration and the loaded app.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from narthex.core.errors import NarthexError
from narthex.core.problems import Finding
from narthex.settings import Settings
from narthex_tools.domain.loader import load_project
from narthex_tools.domain.models import FileOwnership, NarthexProject, ProjectValidationError
from narthex_tools.domain.projection import LayoutIssueKind, project_layout

from .load import import_module

if TYPE_CHECKING:
    from pathlib import Path

    from narthex.app import App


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
    """Find the nearest pyproject for a target, including a src/ import root."""
    target_directory = _target_directory(target, path)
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
    except NarthexError as exc:
        message = str(exc) if exc.hint is None else f"{exc}; {exc.hint}"
        return ProjectContext(root, None, (_project_finding(name, message),), name)
    return ProjectContext(root, project, name=name)


def layout_findings(context: ProjectContext, *, app_name: str) -> list[Finding]:
    """The required and stale paths in the declared projection.

    Unexpected user-owned files are deliberately not findings here. They are
    information, not a closed whitelist, and must not make ``check`` fail.
    """
    if context.project is None:
        return []
    generated = {item.path: item for item in context.project.generated}
    findings: list[Finding] = []
    for issue in project_layout(context.project).validate(context.root).errors:
        if issue.kind == LayoutIssueKind.MISSING:
            if issue.ownership == FileOwnership.GENERATED:
                declaration = generated.get(issue.path)
                template = f"; restore or regenerate it from {declaration.template}" if declaration is not None else ""
                message = f"{issue.path}: required generated file is missing{template}"
            else:
                message = f"{issue.path}: required file is missing; create it or mark its layout entry optional"
            rule = "layout-missing"
        else:
            declaration = generated.get(issue.path)
            template = f" from {declaration.template}" if declaration is not None else ""
            message = f"{issue.path}: generated file differs from its declaration{template}; regenerate it or update the declaration"
            rule = "layout-stale"
        findings.append(Finding(rule, message, (app_name, "layout"), issue.path))
    return findings


def _model_reference(settings: Settings[Any]) -> str:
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
        raise NarthexError(f"{module_name} has no attribute {attribute!r}") from None


def _settings_findings(app: App[Any], context: ProjectContext) -> list[Finding]:
    """Validate runtime settings and, when declared, their static reference."""
    findings: list[Finding] = []
    # Read through getattr: malformed runtime declarations must remain
    # diagnostics even though App.settings is annotated as Settings | None.
    settings: Any = getattr(app, "settings", None)
    if settings is not None and not isinstance(settings, Settings):
        findings.append(Finding("settings", "app settings must be a Settings service", (app.name, "settings")))
        return findings
    if isinstance(settings, Settings):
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
    except NarthexError as exc:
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
    if declared is settings or declared is settings.model or (isinstance(declared, Settings) and declared.model is settings.model):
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


def check_findings(app: App[Any], context: ProjectContext) -> list[Finding]:
    """All project and settings findings for ``check``."""
    return [*context.findings, *layout_findings(context, app_name=app.name), *_settings_findings(app, context)]


def _display_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _config_probe(app: App[Any], context: ProjectContext) -> Settings[Any] | None:
    """The runtime service, or a discovery-only probe for a static declaration."""
    if isinstance(app.settings, Settings):
        return app.settings
    specification = context.project.settings if context.project is not None else None
    if specification is not None:
        return Settings(_ConfigModel, file_format=specification.file_format)
    return None


def target_rows(target: str, app: App[Any], context: ProjectContext) -> list[dict[str, str]]:
    """The target-aware rows appended to ``doctor``'s environment report.

    These are diagnostics, not gates. In particular, an absent optional config
    file and a missing settings service do not change the environment's exit
    status; ``check`` is the command that enforces project declarations.
    """
    rows = [{"check": "target", "found": target, "what": f"loaded app {app.name}"}]
    settings = app.settings if isinstance(app.settings, Settings) else None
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

    probe = _config_probe(app, context)
    if probe is None:
        rows.append({"check": "config", "found": "not applicable", "what": "no settings model; no local config file to load"})
    else:
        try:
            discovered = probe.discover(context.root, app_name=app.name)
        except NarthexError as exc:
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
