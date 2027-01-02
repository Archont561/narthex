"""The reference of a document with provenance is Python's, byte for byte (TASK-97).

``conformance/tools/reference.json`` is one document -- two commands, one of
them with a hook-shaped dependency and a declaration site, the other with none
-- and ``reference.md`` is what this package's own renderer writes for it. The
Rust face's ``docs`` command is held to the same bytes, so the two faces agree
about the sentence a location is reported in, not just about its fields.
"""

from __future__ import annotations

import json
from pathlib import Path

from narthex_tools.services.reference import reference

#: The repository root, three directories above this test.
ROOT = Path(__file__).resolve().parents[3]

#: Where the cross-face fixture lives.
FIXTURES = ROOT / "conformance" / "tools"


def test_the_golden_is_the_renderers_output() -> None:
    document = json.loads((FIXTURES / "reference.json").read_text(encoding="utf-8"))
    golden = (FIXTURES / "reference.md").read_text(encoding="utf-8")
    assert reference(document) == golden, "conformance/tools/reference.md is stale: regenerate it with the same document"


def test_the_golden_reports_where_a_command_is_declared() -> None:
    """A location that reached the document is a location the reader is told."""
    golden = (FIXTURES / "reference.md").read_text(encoding="utf-8")
    assert "Defined at `src/ledger.rs:12`." in golden
    assert "### `ledger list`" in golden
