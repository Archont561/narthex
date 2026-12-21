"""The pipeline fixtures are the reference implementation's own answers.

task-34 pins the pipeline's byte contract: the cases under
``crates/narthex-core/tests/fixtures/pipeline/`` are what Python's
``engine.drive`` answers for each line -- exit code, records, stdout,
stderr and the trace of what crossed -- with a host whose answers are
scripted, and the Rust pipeline must reproduce them exactly. This test
regenerates the fixtures from ``pipeline_fixtures`` by running the
reference engine again and fails when the two differ, so a change to the
reference is either a regeneration (the command is in that module's
docstring) or a failing test here -- the fixtures are checked against the
code they describe, not merely kept.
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
    source = FIXTURES / "pipeline_fixtures.py"
    spec = importlib.util.spec_from_file_location("pipeline_fixtures", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so that a second load in one session finds this
    # module, and so the functions it defines are named `pipeline_fixtures`
    # in the IR -- the key both sides script a crossing by.
    sys.modules["pipeline_fixtures"] = module
    spec.loader.exec_module(module)
    return module


def _assert_fresh(kind: str, produced: dict[str, str]) -> None:
    """Every produced fixture matches the committed file, and neither has extras."""
    assert produced, f"the fixture module produces {kind}"
    for name, text in produced.items():
        committed = (FIXTURES / kind / f"{name}.json").read_text(encoding="utf-8")
        assert text == committed, f"{kind}/{name}.json is stale; regenerate with the command in pipeline_fixtures.py"
    on_disk = sorted(path.stem for path in (FIXTURES / kind).glob("*.json"))
    assert sorted(produced) == on_disk, f"every committed {kind} fixture is produced"


def test_pipeline_fixtures_are_the_reference_implementations_answers() -> None:
    _assert_fresh("pipeline", _load().all())
