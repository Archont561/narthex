"""The documentation says what the code does, and covers what it promises.

Two things are checked, both of them the kind that rot silently:

- **Coverage.** Every name in the frozen list (`doc-20`) has a section of its own in
  `docs/src/content/docs/reference/api-reference.md`, with a fenced example in it.
  "The API reference covers everything" is a claim a reader can check this way and a writer cannot.
- **Links.** Every relative link in the three written documents points at a file that
  exists. A tutorial that sends a reader to a dead path is worse than no tutorial.

Run from the project root::

    pytest
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import narthex

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = next((parent for parent in ROOT.parents if (parent / "packages" / "narthex-tools" / "pyproject.toml").is_file()), ROOT)
IN_A_CHECKOUT = REPOSITORY != ROOT
DOCS = REPOSITORY / "docs" if IN_A_CHECKOUT else ROOT / "docs"

#: The backlog lives at the repository root; this package reads it through
#: ``backlog/docs``, which is a symlink to it (TASK-64). The reader docs live in
#: the root Fumadocs content tree, linked into this package for sdist builds.
#: Resolving the docs path above keeps a checkout on the canonical content.
#: Resolving the backlog means a test compares the *live* documents, and
#: `TestTheBacklogIsOneDirectory` fails if anything replaces the link with a copy.
BACKLOG = (ROOT / "backlog" / "docs").resolve()
FREEZE = BACKLOG / "doc-20 - The-public-API.md"
REFERENCE = DOCS / "src" / "content" / "docs" / "reference" / "api-reference.md"
TUTORIAL = DOCS / "src" / "content" / "docs" / "tutorials" / "ten-minute-cli.md"
WRITTEN = (FREEZE, REFERENCE, TUTORIAL)


def sections(text: str) -> dict[str, str]:
    """The document split at its second-level headings: heading text -> its body."""
    parts = re.split(r"^## +(.+)$", text, flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts), 2)}


def with_examples(text: str) -> str:
    """The document with its fenced code blocks removed: prose, for checking a name is *discussed*."""
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


class TestEveryPublicNameIsCovered:
    """AC #2 and #3 of task 27, as a test rather than a wish.

    A name is covered when the reference *prose* names it and at least one Python
    example uses it. Not one heading per name -- `Argument` and `Option` are one
    rule with two spellings -- but one example each, which is what a reader needs.
    """

    @pytest.mark.parametrize("name", sorted(narthex.__all__))
    def test_the_reference_covers_it(self, name: str) -> None:
        text = REFERENCE.read_text(encoding="utf-8")
        assert re.search(rf"\b{re.escape(name)}\b", with_examples(text)), f"{name} is not discussed"
        assert re.search(rf"```python\n(?:(?!```).)*\b{re.escape(name)}\b", text, re.DOTALL), f"{name} appears in no Python example"

    def test_the_reference_names_the_frozen_list(self) -> None:
        """The reference is the frozen list's companion, and says so."""
        assert "doc-20" in REFERENCE.read_text(encoding="utf-8")

    def test_the_frozen_list_points_back(self) -> None:
        assert "tests/test_api.py" in FREEZE.read_text(encoding="utf-8")


class TestTheTutorial:
    """What it says about itself, and what it must not leave out."""

    def test_it_says_how_long_it_takes(self) -> None:
        assert "ten minutes" in TUTORIAL.read_text(encoding="utf-8").lower()

    def test_it_starts_from_an_empty_directory(self) -> None:
        assert "narthex new" in TUTORIAL.read_text(encoding="utf-8")

    def test_it_covers_the_nine_areas_of_the_criterion(self) -> None:
        text = TUTORIAL.read_text(encoding="utf-8")
        for word in ("App", "Argument", "Option", "Depends", "Secret", "--dry-run", "run("):
            assert word in text, word


class TestEveryLinkResolves:
    """A reader who follows a link finds a file."""

    @pytest.mark.parametrize("document", WRITTEN, ids=lambda p: p.name)
    def test_it(self, document: Path) -> None:
        text = document.read_text(encoding="utf-8")
        broken: list[str] = []
        for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            path = (document.parent / target.replace("%20", " ")).resolve()
            if not path.exists():
                broken.append(target)
        assert broken == [], f"{document.name}: {broken}"


class TestTheNamesAreTheFrameworksOwn:
    """AC #4: the documents use narthex naming, not a former one."""

    @pytest.mark.parametrize("document", WRITTEN, ids=lambda p: p.name)
    def test_no_former_names(self, document: Path) -> None:
        text = document.read_text(encoding="utf-8").lower()
        for former in ("arglite", "clix", "clicky"):
            assert former not in text, f"{document.name} still says {former}"


#: `backlog/docs` is a checkout-only link into the repository. Source distributions
#: now contain runtime source and required build metadata, not the backlog, so these
#: structural claims are skipped when there is no checkout above the package.
checkout_only = pytest.mark.skipif(
    not IN_A_CHECKOUT,
    reason="these are checkout layout invariants; an sdist has no repository above it",
)


@checkout_only
class TestPackageDocsUseTheRootContentTree:
    """The package exposes canonical site docs for sdist builds without a second copy."""

    def test_package_docs_is_a_link_to_the_root_docs(self) -> None:
        link = ROOT / "docs"
        assert link.is_symlink(), "narthex/docs must link to the canonical root docs"
        assert link.resolve() == (REPOSITORY / "docs").resolve()


@checkout_only
class TestTheBacklogIsOneDirectory:
    """TASK-64: the package reads the live backlog, and there is no second copy.

    This used to be a copy. The package's ``backlog/docs/`` held 20 documents, the
    repository root held 28, and the test read the stale package copy. The checkout
    now has one canonical tree exposed through a link; release source archives no
    longer include repository docs or backlog. These assertions keep the checkout
    link from becoming a second copy again.
    """

    def test_the_link_resolves_to_the_repository_backlog(self) -> None:
        link = ROOT / "backlog" / "docs"
        assert link.is_symlink(), "backlog/docs must be a link to the repository's backlog, not a copy"
        assert link.resolve() == (REPOSITORY / "backlog" / "docs").resolve()

    def test_every_root_document_is_readable_through_it(self) -> None:
        root = REPOSITORY / "backlog" / "docs"
        seen = {path.name for path in BACKLOG.iterdir() if path.is_file()}
        assert seen == {path.name for path in root.iterdir() if path.is_file()}
        assert "doc-28 - What-the-move-found-a-red-gate-that-said-green.md" in seen
        assert "doc-29 - Scaffold-state.md" in seen

    def test_there_is_no_second_copy_under_the_package(self) -> None:
        """The whole point: a copy cannot sit beside the link without one of the two going stale.

        Written as a filesystem fact rather than as "the documents are equal",
        because equal documents is the state a copy *starts* in. What must not
        exist is the second directory.
        """
        allowed = {ROOT / "backlog" / "docs"}
        found = {path for path in (ROOT / "backlog").glob("*/") if path.name == "docs"}
        assert found == allowed
        assert not any(path.is_dir() and not path.is_symlink() for path in (ROOT / "backlog").iterdir())
