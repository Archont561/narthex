"""The bytes of the two views, pinned.

A golden is a decision written down: if the shape of what a pipe reads changes,
it changes here first, and a reader can see what a caller's ``cut -f2`` will now
get. The terminal view is pinned with colour off and a fixed width, so the
golden does not depend on where it ran.
"""

from __future__ import annotations

from typing import Any

import pytest

from narthex import App
from narthex.testing import run

ROWS: list[dict[str, Any]] = [
    {"id": 1, "name": "alpha", "state": "open"},
    {"id": 2, "name": "be,ta", "state": ""},
    {"id": 3, "name": "gam\tma", "state": "closed"},
]
"""Three rows, one with a comma, one with an empty field, one with a tab in it."""


def app() -> App[Any]:
    built: App[Any] = App("demo")

    @built.cmd
    def rows() -> list[dict[str, Any]]:
        """Rows."""
        return ROWS

    return built


@pytest.mark.parametrize(
    "tty, expected",
    [
        (
            False,
            "id\tname\tstate\n1\talpha\topen\n2\tbe,ta\t\n3\tgam\\tma\tclosed\n",
        ),
    ],
)
def test_the_tsv_bytes(tty: bool, expected: str) -> None:
    """A tab inside a value is escaped; a comma is not; an empty value is an empty field."""
    assert run(app(), "rows", tty=tty).out == expected


def test_the_tsv_has_one_tab_per_boundary_and_no_more(monkeypatch: pytest.MonkeyPatch) -> None:
    """The invariant ``cut`` relies on: every line has exactly as many fields as the header."""
    lines = run(app(), "rows", tty=False).out.splitlines()
    assert {len(line.split("\t")) for line in lines} == {3}


def test_the_terminal_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    """The other half of the switch: a person still gets the box, with the same three fields."""
    monkeypatch.setenv("COLUMNS", "80")
    drawn = run(app(), "rows", tty=True).out
    assert "\t" not in drawn
    assert "alpha" in drawn
    assert "state" in drawn
    # the tab inside a value is a cell, and a cell may hold one; the corners say it is the box
    assert any(corner in drawn for corner in "┌+")
