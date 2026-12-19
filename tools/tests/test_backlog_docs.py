"""Regression tests for the backlog-document title contract."""

from __future__ import annotations

from pathlib import Path

from narthex_repo.backlog_docs import validate_document


def test_complete_document_uses_one_title_everywhere() -> None:
    text = """---
id: doc-7
title: Example design note
type: specification
created_date: '2026-12-03T00:00:00Z'
updated_date: '2026-12-03T00:00:00Z'
---
# Example design note

The body follows the title.
"""

    assert validate_document(Path("doc-7 - Example-design-note.md"), text) == []


def test_title_mismatch_is_rejected() -> None:
    text = """---
id: doc-7
title: Example design note
type: specification
---
# Different heading
"""

    assert "the H1 title must exactly match the front matter `title`" in validate_document(Path("doc-7 - Example-design-note.md"), text)


def test_filename_slug_must_match_the_title() -> None:
    text = """---
id: doc-7
title: Example design note
type: specification
---
# Example design note
"""

    assert "filename title slug must match the front matter title" in validate_document(Path("doc-7 - Other-title.md"), text)


def test_created_and_updated_dates_are_a_pair() -> None:
    text = """---
id: doc-7
title: Example design note
type: specification
created_date: '2026-12-03T00:00:00Z'
---
# Example design note
"""

    assert "`created_date` and `updated_date` must be present together" in validate_document(Path("doc-7 - Example-design-note.md"), text)
