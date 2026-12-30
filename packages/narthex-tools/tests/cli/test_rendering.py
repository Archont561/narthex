"""Real usage of the tools' record renderers and JSON codecs."""

from __future__ import annotations

import json
from typing import Any

from narthex import App, codec, testing
from narthex_tools import renderers
from narthex_tools.app import app as tools_app
from narthex_tools.contracts.records import Finding, Report, finding_record, report_record

FINDINGS = (
    Finding("docs", "missing help", ("demo", "bare"), "app.py", 7),
    Finding("print", "writes stdout", ("demo", "loud")),
)


def finding_app() -> App[Any]:
    """An app whose commands return the two records the tools composition registers."""
    app: App[Any] = App("rendering")
    renderers.register(app)

    @app.cmd
    def findings() -> list[Finding]:
        """Return findings for the per-item renderer."""
        return list(FINDINGS)

    @app.cmd
    def report() -> Report:
        """Return a report for the nested renderer and codec."""
        return Report("demo", 2, 3, list(FINDINGS))

    return app


class TestRecordRendering:
    def test_the_composition_root_registers_both_record_forms(self) -> None:
        assert tools_app.renderer_for(Report) is not None
        assert tools_app.renderer_for(Finding) is not None
        report = Report("demo", 2, 3, list(FINDINGS))
        assert codec.json_of(report) == report_record(report)
        assert codec.json_of([report]) == [report_record(report)]

    def test_a_report_uses_its_renderer_and_nested_codecs(self) -> None:
        app = finding_app()
        report = Report("demo", 2, 3, list(FINDINGS))

        text = testing.run(app, "report")
        assert text.code == 0
        assert text.out == ("demo: 2 problem(s)\n  demo bare (app.py:7): missing help\n  demo loud: writes stdout\n")
        assert text.records == [report]

        machine = testing.run(app, "--json", "report")
        assert machine.code == 0
        assert json.loads(machine.out) == report_record(report)
        assert machine.records == [report]

    def test_a_list_of_findings_uses_the_item_renderer_and_codec(self) -> None:
        app = finding_app()

        text = testing.run(app, "findings")
        assert text.code == 0
        assert text.out == "demo bare (app.py:7): missing help\ndemo loud: writes stdout\n"
        assert text.records == [list(FINDINGS)]

        machine = testing.run(app, "--json", "findings")
        assert machine.code == 0
        assert json.loads(machine.out) == [finding_record(item) for item in FINDINGS]
        assert machine.records == [list(FINDINGS)]
