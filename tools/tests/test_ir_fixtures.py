"""The IR fixtures narthex-core round-trips are the Python writer's own bytes.

task-30 pins the byte contract: the Rust reader reads what the Python writer
writes, and ``crates/narthex-core/tests/fixtures`` is that contract checked in.
This test regenerates the fixtures from ``ir_documents`` and fails when the two
differ, so a change to the writer is either a regeneration (the command is in
that module's docstring) or a failing test here -- the fixtures are checked
against the code they describe, not merely kept.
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
    source = FIXTURES / "ir_documents.py"
    spec = importlib.util.spec_from_file_location("ir_documents", source)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so dataclasses in the module can resolve their
    # own ``__module__``; a module object that was never in sys.modules is
    # ``None`` there, and every @dataclass in it crashes on that.
    sys.modules["ir_documents"] = module
    spec.loader.exec_module(module)
    return module


def _assert_fresh(kind: str, produced: dict[str, str]) -> None:
    """Every produced fixture matches the committed file, and neither has extras."""
    assert produced, f"the fixture module produces {kind}"
    for name, text in produced.items():
        committed = (FIXTURES / kind / f"{name}.json").read_text(encoding="utf-8")
        assert text == committed, f"{kind}/{name}.json is stale; regenerate with the command in ir_documents.py"
    on_disk = sorted(path.stem for path in (FIXTURES / kind).glob("*.json"))
    assert sorted(produced) == on_disk, f"every committed {kind} fixture is produced"


def test_documents_are_the_reference_writers_bytes() -> None:
    _assert_fresh("documents", _load().documents())


def test_refusals_are_the_reference_writers_bytes() -> None:
    _assert_fresh("refusals", _load().refusals())
