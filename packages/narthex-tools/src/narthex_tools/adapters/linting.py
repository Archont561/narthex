"""Framework-independent traversal of live declaration-shaped objects.

No Narthex class is imported here.  Providers pass the runtime startup error
type, while the rest of this adapter works with the objects' structural API.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from narthex_tools.contracts.records import Finding, LintAt, Report
from narthex_tools.services import linter, manifest

if TYPE_CHECKING:
    from pathlib import Path


def _problem(problem: Any, path: tuple[str, ...]) -> Finding:
    return Finding("problem", problem.message, problem.path or path, problem.file, problem.line)


def _lint_group(group: Any, at: LintAt, report: Report, *, builtin: bool = False) -> None:
    rules = linter.BUILTIN_RULES if builtin else linter.RULES
    report.findings.extend(rules.check(group, at))
    declared = group.declarations
    for command in (declared.own, *declared.commands):
        if command is None:
            continue
        report.commands += 1
        report.params += len(command.inputs)
        report.findings.extend(rules.check(command, at if command is declared.own else at.under(command.name)))
    for hook in declared.hooks:
        report.findings.extend(rules.check(hook, at))
    for renderer in declared.renderers:
        report.findings.extend(rules.check(renderer, at))
    for mount in declared.mounts:
        _lint_group(mount.group, at.under(mount.name), report, builtin=builtin or mount.builtin)


def lint_app(root: Any, *, base: Path | None = None, startup_error: type[Exception] | None = None) -> Report:
    """Lint a live app through its structural tree/declaration interface."""
    report = Report(app=root.name)
    try:
        root.tree()
    except Exception as exc:
        if startup_error is not None and not isinstance(exc, startup_error):
            raise
        problems = getattr(exc, "problems", None)
        if problems is None:
            raise
        report.findings.extend(_problem(problem, (root.name,)) for problem in problems)
        return report
    _lint_group(root, LintAt((root.name,), base), report)
    return report


def stale_manifest(root: Any, *, base: Path | None = None, startup_error: type[Exception] | None = None) -> Finding | None:
    """Return the manifest drift finding for a live app, if one exists."""
    if base is None:
        return None
    written = base / manifest.MANIFEST
    if not written.is_file():
        return None
    try:
        root.tree()
    except Exception as exc:
        if startup_error is not None and not isinstance(exc, startup_error):
            raise
        if getattr(exc, "problems", None) is None:
            raise
        return None
    stale = manifest.difference(written.read_text(encoding="utf-8"), root.document(base=base))
    if stale is None:
        return None
    return Finding(linter.STALE, f"the manifest has gone stale: {stale}", (root.name,), manifest.MANIFEST, None)


__all__ = ["lint_app", "stale_manifest"]
