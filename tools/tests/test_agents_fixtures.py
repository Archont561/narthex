"""The agent fixtures are the reference's own answers (task-96).

The Rust face projects `tools/list` and the skill document from the IR
document; these files are what the reference produced from the same
declaration, so a stale fixture is a parity defect on one side or the other.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from narthex_repo import agents_fixtures

if TYPE_CHECKING:
    import pytest


def test_the_committed_fixtures_are_the_references_answers() -> None:
    for name, text in agents_fixtures.documents().items():
        path = agents_fixtures.ROOT / name
        assert path.is_file(), f"conformance/agents/{name} is missing: run `crossgrain run agents-fixtures`"
        assert path.read_text(encoding="utf-8") == text, f"conformance/agents/{name} is stale: run `crossgrain run agents-fixtures`"


def test_the_check_agrees_with_a_regenerated_fixture() -> None:
    assert agents_fixtures.main(["--check"]) == 0


def test_an_unknown_argument_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    assert agents_fixtures.main(["--write"]) == 2
    assert "unknown argument" in capsys.readouterr().err


def test_the_surface_carries_no_locations() -> None:
    """A fixture that moved with every edit would fail for the wrong reason."""
    surface = agents_fixtures.documents()["surface.json"]
    for key in agents_fixtures.LOCATIONS:
        assert f'"{key}"' not in surface, key
    assert '"module": "__main__"' not in surface, "the module name is the package's, however it was loaded"


def test_the_protocol_fixture_answers_every_request() -> None:
    """The client pipelines its requests and closes at once: nothing may be lost."""
    answers = agents_fixtures.answers()
    asked = sorted(str(request["id"]) for request in agents_fixtures.REQUESTS if "id" in request)
    assert list(answers) == asked
