"""JSON codecs for tool records, registered by the composition root.

The functions stay framework-independent. The composition root supplies the
runtime's codec registry, so this presentation layer does not import Narthex
itself.
"""

from __future__ import annotations

from typing import Any

from narthex_tools.contracts.records import Finding, Report, finding_record, report_record


def _encode_record(record: dict[str, Any], path: str, encode: Any) -> dict[str, Any]:
    """Encode every field while retaining the record's field order."""
    return {name: encode(value, f"{path}.{name}") for name, value in record.items()}


def finding_json(finding: Finding, path: str, encode: Any) -> dict[str, Any]:
    """Write one finding, including its nested path and optional location."""
    return _encode_record(finding_record(finding), path, encode)


def report_json(report: Report, path: str, encode: Any) -> dict[str, Any]:
    """Write a report and let the finding codec handle each nested finding."""
    record = report_record(report)
    # Encode the records themselves, rather than the dictionaries made by
    # report_record, so a report exercises both registered codecs.
    record["findings"] = report.findings
    return _encode_record(record, path, encode)


def register(codec: Any) -> None:
    """Register the report and finding JSON forms on a codec registry."""
    codec.json(Finding)(finding_json)
    codec.json(Report)(report_json)


__all__ = ["finding_json", "register", "report_json"]
