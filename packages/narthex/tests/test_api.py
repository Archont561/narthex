"""The public API is frozen and listed: this test reads the list and checks the code against it.

The promise is in ``backlog/docs/doc-20 - The-public-API.md``. A promise kept in a
document nobody checks is a comment, so this test parses the document's tables and
compares them, both ways, with what the packages actually export:

- a name *listed* but not exported is a broken promise to the reader;
- a name *exported* but not listed is a promise nobody wrote down.

The second is the more interesting failure: it is how a private helper quietly
becomes something a user imports, and it is why ``__all__`` is not enough on its
own -- ``from narthex import X`` works for anything in the namespace.

Run from the project root::

    pytest
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import narthex
import narthex.testing as testing_api

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = next(
    (parent for parent in ROOT.parents if (parent / "packages" / "narthex-tools" / "pyproject.toml").is_file()),
    ROOT,
)
DOC = (REPOSITORY / "backlog" / "docs" / "doc-20 - The-public-API.md").resolve()

pytestmark = pytest.mark.skipif(
    not DOC.is_file(),
    reason="the public API contract is in the repository backlog, outside the package",
)


def documented() -> tuple[set[str], set[str]]:
    """The names the document lists for ``narthex`` and for ``narthex.testing``.

    Read from the markdown tables only, in the two sections that have one: a name
    mentioned in a sentence is not a listing, and the tables are the listing.
    """
    text = DOC.read_text(encoding="utf-8")
    head, rest = text.split("## 2. `narthex.testing`", 1)
    testing, _ = rest.split("## 3.", 1)
    return _names(head.split("## 1.", 1)[1]), _names(testing)


def _names(section: str) -> set[str]:
    """Every name in the first column of a table row, out of the backticks."""
    names: set[str] = set()
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        first = line.split("|")[1].strip()
        if first in ("Name", "") or set(first) <= set("-: "):
            continue
        names.update(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)", first))
    return names


def test_the_document_lists_something() -> None:
    """A parse that found nothing would make every test below vacuously true."""
    top, testing = documented()
    assert len(top) > 20, sorted(top)
    assert testing == {"run", "Result"}, testing


class TestEveryListedNameExists:
    """A name in the document is importable from the module that promises it."""

    def test_the_top_level_names(self) -> None:
        missing = sorted(name for name in documented()[0] if not hasattr(narthex, name))
        assert missing == [], f"listed in doc-20 but not importable from narthex: {missing}"

    def test_the_testing_names(self) -> None:
        missing = sorted(name for name in documented()[1] if not hasattr(testing_api, name))
        assert missing == [], f"listed in doc-20 but not in narthex.testing: {missing}"


class TestEveryExportedNameIsListed:
    """``__all__`` and the document agree, in both directions."""

    def test_the_top_level_all_is_exactly_the_document(self) -> None:
        assert set(narthex.__all__) == documented()[0]

    def test_the_testing_all_is_exactly_the_document(self) -> None:
        assert set(testing_api.__all__) == documented()[1]

    def test_nothing_public_is_reachable_and_undeclared(self) -> None:
        """A public attribute not in ``__all__`` is a name users can import by accident."""
        stray = sorted(name for name in dir(narthex) if not name.startswith("_") and name not in set(narthex.__all__) and not _is_module(name))
        assert stray == [], f"public in narthex but not in __all__: {stray}"

    def test_the_version_is_reachable_and_private_enough(self) -> None:
        """``__version__`` is the one dunder an app reads, and it is not in ``__all__`` on purpose.

        The value is not written here: a literal in a test is a second place to bump, and
        the package release check (`narthex:check-tag`) reads the manifest. So the test asks
        the manifest what the version is and checks the code agrees.
        """
        import tomllib

        declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        assert narthex.__version__ == declared, f"__init__ says {narthex.__version__}, pyproject says {declared}"
        assert "__version__" not in narthex.__all__


def _is_module(name: str) -> bool:
    """True for a subpackage reachable as an attribute, which the document does not promise."""
    import types

    return isinstance(getattr(narthex, name, None), types.ModuleType)


class TestTheExitCodesArePromised:
    """The codes in the document's table are the codes the errors carry."""

    @pytest.mark.parametrize(
        "error, code",
        [
            ("UsageError", 2),
            ("Refused", 3),
            ("NotFound", 4),
            ("Conflict", 5),
            ("StartupError", 1),
            ("OutputError", 1),
        ],
    )
    def test_the_code(self, error: str, code: int) -> None:
        from narthex.core.errors import exit_code_of

        raised = getattr(narthex, error)("x")
        assert exit_code_of(raised) == code, error
        assert error in DOC.read_text(encoding="utf-8")

    def test_every_error_is_one_error(self) -> None:
        for name in ("UsageError", "Refused", "NotFound", "Conflict", "StartupError", "OutputError"):
            assert issubclass(getattr(narthex, name), narthex.NarthexError), name


class TestTheStatedExceptions:
    """The document says what is *not* promised; two of those claims are worth checking."""

    def test_the_ir_version_is_published_so_a_consumer_can_check(self) -> None:
        from narthex.core.declarations.base import IR_VERSION

        assert isinstance(IR_VERSION, int)
        assert IR_VERSION > 0

    def test_the_app_takes_the_output_port_without_its_implementations_being_promised(self) -> None:
        """``App(output=...)`` is promised; ``PlainOutput`` and ``RichOutput`` are not."""
        import inspect

        from narthex.app import App

        assert "output" in inspect.signature(App.__init__).parameters
        assert "PlainOutput" not in narthex.__all__
        assert "RichOutput" not in narthex.__all__
