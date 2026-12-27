"""The help and failure fixtures are the reference implementation's own answers.

task-32 pins the stage's byte contract: the outcomes under
``crates/narthex-core/tests/fixtures/help/`` and ``.../errors/`` are what
Python's ``help_context``, ``render_help``, the output port's wrap,
``exit_code_of``, ``failure_body`` and ``_failure_nodes`` say about each node
and each failure, and the Rust side must produce them exactly. This test
regenerates the fixtures from ``help_fixtures`` and fails when the two
differ, so a change to the reference is either a regeneration (the command
is in that module's docstring) or a failing test here -- the fixtures are
checked against the code they describe, not merely kept.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

REPOSITORY = Path(__file__).resolve().parents[2]
FIXTURES = REPOSITORY / "crates" / "narthex-core" / "tests" / "fixtures"


def _load() -> ModuleType:
    """The fixture module, loaded from the path it lives at under the crate."""
    source = FIXTURES / "help_fixtures.py"
    spec = importlib.util.spec_from_file_location("help_fixtures", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so that a second load in one session finds this
    # module, and so dataclasses in it can resolve their own ``__module__``.
    sys.modules["help_fixtures"] = module
    spec.loader.exec_module(module)
    return module


def _assert_fresh(kind: str, produced: dict[str, str]) -> None:
    """Every produced fixture matches the committed file, and neither has extras."""
    assert produced, f"the fixture module produces {kind}"
    for name, text in produced.items():
        committed = (FIXTURES / kind / f"{name}.json").read_text(encoding="utf-8")
        assert text == committed, f"{kind}/{name}.json is stale; regenerate with the command in help_fixtures.py"
    on_disk = sorted(path.stem for path in (FIXTURES / kind).glob("*.json"))
    assert sorted(produced) == on_disk, f"every committed {kind} fixture is produced"


def test_help_fixtures_are_the_reference_implementations_answers() -> None:
    module = _load()
    _assert_fresh("help", module.all())
    _assert_fresh("errors", module.errors_all())
