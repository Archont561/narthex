"""The argv stage fixtures are the reference implementation's own answers.

task-31 pins the stage's byte contract: the outcomes under
``crates/narthex-core/tests/fixtures/argv/`` are what Python's
``version_flag``, ``resolve``, ``parse`` and argv/env/default precedence say
about each line, and the Rust binder must produce them exactly. This test
regenerates the fixtures from ``argv_fixtures`` and fails when the two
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
    source = FIXTURES / "argv_fixtures.py"
    spec = importlib.util.spec_from_file_location("argv_fixtures", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so that a second load in one session finds this
    # module, and so dataclasses in it can resolve their own ``__module__``.
    sys.modules["argv_fixtures"] = module
    spec.loader.exec_module(module)
    return module


def _assert_fresh(kind: str, produced: dict[str, str]) -> None:
    """Every produced fixture matches the committed file, and neither has extras."""
    assert produced, f"the fixture module produces {kind}"
    for name, text in produced.items():
        committed = (FIXTURES / kind / f"{name}.json").read_text(encoding="utf-8")
        assert text == committed, f"{kind}/{name}.json is stale; regenerate with the command in argv_fixtures.py"
    on_disk = sorted(path.stem for path in (FIXTURES / kind).glob("*.json"))
    assert sorted(produced) == on_disk, f"every committed {kind} fixture is produced"


def test_argv_fixtures_are_the_reference_implementations_answers() -> None:
    _assert_fresh("argv", _load().all())
