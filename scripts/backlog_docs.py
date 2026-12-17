"""Check the title, metadata, and filename contract for backlog design notes."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "backlog" / "docs"
FILENAME = re.compile(r"^doc-(?P<number>[1-9]\d*) - (?P<slug>[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\.md$")
FIELD = re.compile(r"^(?P<key>[a-z_]+):\s*(?P<value>.*?)\s*$")
ALLOWED_TYPES = frozenset({"decision", "guide", "other", "readme", "specification", "status"})
REQUIRED_FIELDS = ("id", "title", "type")
OPTIONAL_DATE_FIELDS = ("created_date", "updated_date")
ALLOWED_FIELDS = frozenset((*REQUIRED_FIELDS, *OPTIONAL_DATE_FIELDS))


def _scalar(value: str) -> str:
    """Unquote the simple YAML scalars used by the backlog headers."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return value
        return decoded if isinstance(decoded, str) else value
    return value


def _slug(value: str) -> str:
    """Normalize a title or filename suffix to lowercase hyphen-case."""
    return re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")


def _date_errors(fields: dict[str, str]) -> list[str]:
    """Return violations for the paired ISO-8601 dates, when either is supplied."""
    errors: list[str] = []
    for key in OPTIONAL_DATE_FIELDS:
        date_value = fields.get(key)
        if date_value:
            try:
                datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            except ValueError:
                errors.append(f"`{key}` must be an ISO-8601 date or timestamp")
    return errors


def validate_document(path: Path, text: str) -> list[str]:
    """Return contract violations for one `doc-N - Title-Slug.md` document."""
    errors: list[str] = []
    filename_match = FILENAME.fullmatch(path.name)
    if filename_match is None:
        errors.append("filename must follow `doc-N - Title-Slug.md`")

    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return [*errors, "document must start with YAML front matter"]
    try:
        closing = lines.index("---", 1)
    except ValueError:
        return [*errors, "YAML front matter has no closing `---`"]

    fields: dict[str, str] = {}
    for line_number, line in enumerate(lines[1:closing], start=2):
        if not line.strip():
            continue
        match = FIELD.fullmatch(line)
        if match is None:
            errors.append(f"front matter line {line_number} is not a simple key/value field")
            continue
        key = match.group("key")
        if key in fields:
            errors.append(f"front matter repeats `{key}`")
            continue
        if key not in ALLOWED_FIELDS:
            errors.append(f"front matter field `{key}` is not part of the backlog-doc format")
            continue
        fields[key] = _scalar(match.group("value"))

    for key in REQUIRED_FIELDS:
        if not fields.get(key):
            errors.append(f"front matter requires a non-empty `{key}` field")

    expected_order = list(REQUIRED_FIELDS)
    has_created = "created_date" in fields
    has_updated = "updated_date" in fields
    if has_created != has_updated:
        errors.append("`created_date` and `updated_date` must be present together")
    elif has_created:
        expected_order.extend(OPTIONAL_DATE_FIELDS)
    actual_order = [line.partition(":")[0] for line in lines[1:closing] if line.strip()]
    if actual_order != expected_order:
        errors.append(f"front matter fields must be ordered as {', '.join(expected_order)}")

    document_id = fields.get("id", "")
    title = fields.get("title", "")
    document_type = fields.get("type", "")
    if filename_match is not None:
        expected_id = f"doc-{filename_match.group('number')}"
        if document_id != expected_id:
            errors.append(f"filename ID `{expected_id}` does not match front matter ID `{document_id}`")
        if title and _slug(filename_match.group("slug")) != _slug(title):
            errors.append("filename title slug must match the front matter title")

    if document_type and document_type not in ALLOWED_TYPES:
        errors.append(f"`type` must be one of: {', '.join(sorted(ALLOWED_TYPES))}")

    errors.extend(_date_errors(fields))

    body = lines[closing + 1 :]
    first_content = next((line for line in body if line.strip()), "")
    heading = re.fullmatch(r"#\s+(.+?)\s*", first_content)
    if heading is None:
        errors.append("the first non-empty body line must be the document's H1 title")
    elif title and heading.group(1) != title:
        errors.append("the H1 title must exactly match the front matter `title`")

    return errors


def check_directory(directory: Path = DOCS) -> list[str]:
    """Validate every Markdown document and ensure its ID is unique."""
    paths = sorted(directory.glob("*.md"))
    if not paths:
        return [f"{directory}: no backlog documents found"]

    errors: list[str] = []
    ids: dict[str, Path] = {}
    for path in paths:
        for message in validate_document(path, path.read_text(encoding="utf-8")):
            errors.append(f"{path}: {message}")
        match = FILENAME.fullmatch(path.name)
        if match is None:
            continue
        document_id = f"doc-{match.group('number')}"
        previous = ids.get(document_id)
        if previous is not None:
            errors.append(f"{path}: duplicate document ID `{document_id}` also appears in {previous}")
        else:
            ids[document_id] = path
    return errors


def main() -> int:
    """Print backlog-document violations and return a task status."""
    errors = check_directory()
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    count = len(tuple(DOCS.glob("*.md")))
    print(f"Backlog docs: {count} document(s) passed title, metadata, and filename checks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
