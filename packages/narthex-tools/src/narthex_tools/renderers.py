"""Text rendering for tool reports, registered by the composition root."""

from __future__ import annotations

from typing import Any

from narthex_tools.contracts.records import Finding, Report, report_record


def render_finding(ctx: Any, finding: Finding) -> str:
    """Render one finding with its command path and source location."""
    location = f" ({finding.location})" if finding.location else ""
    return f"{finding.where}{location}: {finding.message}"


def render_report(ctx: Any, report: Report) -> str:
    """Render one line per problem, or a compact success summary."""
    if not report.findings:
        return f"{report.app}: ok, {report.commands} command(s), {report.params} input(s)"
    lines = [f"{report.app}: {len(report.findings)} problem(s)"]
    for finding in report.findings:
        # Go through the invocation so the finding renderer is selected in the
        # same way as it is for a command that returns a finding directly.
        lines.append(f"  {ctx.render(finding)}")
    return "\n".join(lines)


def register(app: Any) -> None:
    """Register the report and finding renderers on an application-shaped object."""
    app.renderer(Report)(render_report)
    app.renderer(Finding)(render_finding)


__all__ = ["register", "render_finding", "render_report", "report_record"]
