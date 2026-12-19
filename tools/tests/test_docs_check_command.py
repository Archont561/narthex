"""The app's commands take Crossgrain as a port; this test hands the port a fake."""

from __future__ import annotations

from narthex.testing import run
from narthex_repo.app import app
from narthex_repo.ports import ProjectDocs
from narthex_repo.providers.crossgrain import get_crossgrain


class FakeCrossgrain:
    """A Crossgrain that says what a test tells it to, and remembers the project it was asked about."""

    def __init__(self, output: str, returncode: int = 0) -> None:
        self.output = output
        self.returncode = returncode
        self.project: str | None = None

    def project_docs(self, project: str) -> ProjectDocs:
        self.project = project
        return ProjectDocs(output=self.output, returncode=self.returncode)


def test_docs_check_runs_through_the_port_and_passes_on_a_clean_dry_run() -> None:
    fake = FakeCrossgrain("Dry run; no workspace files changed.")

    result = run(app, "docs-check", "narthex", replace={get_crossgrain: lambda: fake})

    assert result.code == 0
    assert fake.project == "narthex"
    assert result.err == ""


def test_docs_check_fails_when_the_dry_run_shows_a_diff() -> None:
    fake = FakeCrossgrain("--- packages/narthex/README.md\n+++ packages/narthex/README.md\n")

    result = run(app, "docs-check", "narthex", replace={get_crossgrain: lambda: fake})

    assert result.code == 1
    assert "stale" in result.err
    assert "docs-generate" in result.err


def test_docs_check_fails_when_crossgrain_itself_fails() -> None:
    fake = FakeCrossgrain("exploded", returncode=3)

    result = run(app, "docs-check", "narthex-tools", replace={get_crossgrain: lambda: fake})

    assert result.code == 1
    assert "failed" in result.err
    assert fake.project == "narthex-tools"


def test_docs_check_refuses_a_project_it_does_not_own() -> None:
    fake = FakeCrossgrain("")

    result = run(app, "docs-check", "other", replace={get_crossgrain: lambda: fake})

    assert result.code == 2
    assert "unknown project" in result.err
    assert fake.project is None
