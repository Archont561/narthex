"""How the data of the ``narthex`` commands prints in a terminal: the report of ``narthex check``.

A report is one value, so both of its forms live here: the record ``--json`` carries and
the text a reader gets. Under ``--json`` no renderer runs: the engine encodes the record
itself.
"""

from __future__ import annotations

from typing import Any

from narthex.runtime.context import AppContext
from narthex_tools.cli.app import app
from narthex_tools.cli.contracts.models import Report


def report_record(report: Report) -> dict[str, Any]:
    """The report as a JSON-serializable record."""
    return {
        "app": report.app,
        "ok": report.ok,
        "commands": report.commands,
        "params": report.params,
        "findings": [
            {
                "rule": item.rule,
                "path": list(item.path),
                "where": item.where,
                "location": item.location,
                "message": item.message,
            }
            for item in report.findings
        ],
    }


@app.renderer(Report)
def render_report(ctx: AppContext[Any], report: Report) -> str:
    """The report as text: one line per problem, or the count of what is fine."""
    if not report.findings:
        return f"{report.app}: ok, {report.commands} command(s), {report.params} input(s)"
    lines = [f"{report.app}: {len(report.findings)} problem(s)"]
    for finding in report.findings:
        location = f" ({finding.location})" if finding.location else ""
        lines.append(f"  {finding.where}{location}: {finding.message}")
    return "\n".join(lines)
