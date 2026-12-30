"""Text rendering for tool reports, registered by the composition root."""

from __future__ import annotations

from typing import Any

from narthex_tools.contracts.records import Report, report_record


def render_report(ctx: Any, report: Report) -> str:
    """Render one line per problem, or a compact success summary."""
    if not report.findings:
        return f"{report.app}: ok, {report.commands} command(s), {report.params} input(s)"
    lines = [f"{report.app}: {len(report.findings)} problem(s)"]
    for finding in report.findings:
        location = f" ({finding.location})" if finding.location else ""
        lines.append(f"  {finding.where}{location}: {finding.message}")
    return "\n".join(lines)


def register(app: Any) -> None:
    """Register the report renderer on an application-shaped object."""
    app.renderer(Report)(render_report)


__all__ = ["register", "render_report", "report_record"]
