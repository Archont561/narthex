"""Shared paths, exceptions and the fixture loader for the parity harness.

Every submodule of the ``parity`` package answers against the repository root
and the reference suite named here, so the locations live in one place rather
than being recomputed per module.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

#: The repository root: the suite, the differences file and the report are
#: all named against it.
REPOSITORY = Path(__file__).resolve().parents[4]

#: The suite both implementations are run over.
SUITE = REPOSITORY / "crates" / "narthex-core" / "tests" / "fixtures" / "pipeline" / "cases.json"

#: The reference implementation's own fixture module: the apps behind the
#: documents, and the entry that runs them.
REFERENCE_MODULE = SUITE.parent.parent / "pipeline_fixtures.py"

#: Where the recorded differences live, each with its reason.
DIFFERENCES = REPOSITORY / "conformance" / "known-differences.json"

#: Where the report lands by default -- under ``target/``, which .gitignore
#: already carries: a report is an answer about a tree, not a source file.
REPORT = REPOSITORY / "target" / "parity" / "report.json"

#: The root example crate and binary that answer for the Rust implementation.
EXAMPLE_CRATE = "conformance"
EXAMPLE = "parity"

#: What both sides are asked to agree on, in the order the report lists them.
CHANNELS = ("exit_code", "records", "stdout", "stderr", "trace", "document")

#: Provenance is normalized only on declaration objects at their IR paths.
#: In particular, these names are ordinary user-data keys inside `$defs` and
#: payload mappings; they are not globally interchangeable with provenance.
DECLARATION_LOCATIONS: dict[str, frozenset[str]] = {
    "command": frozenset({"file", "line", "source"}),
    "dependency": frozenset({"file", "line"}),
    "hook": frozenset({"file", "line", "source"}),
    "renderer": frozenset({"file", "line", "source"}),
    "problem": frozenset({"file", "line"}),
}


class Missing(Exception):
    """A tool the harness needs is not on this machine."""


class Failed(Exception):
    """One side could not be run, or answered with something the harness cannot read."""


def reference_module() -> ModuleType:
    """The fixture module, loaded from the path it lives at under the crate."""
    spec = importlib.util.spec_from_file_location("pipeline_fixtures", REFERENCE_MODULE)
    if spec is None or spec.loader is None:
        raise Failed(f"the reference module at {REFERENCE_MODULE} cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so the functions it defines are named
    # `pipeline_fixtures` in the IR -- the key both sides script a crossing by.
    sys.modules["pipeline_fixtures"] = module
    spec.loader.exec_module(module)
    return module


# Re-exported so submodules and callers reach the type without importing it.
__all__ = [
    "CHANNELS",
    "DECLARATION_LOCATIONS",
    "DIFFERENCES",
    "EXAMPLE",
    "EXAMPLE_CRATE",
    "REFERENCE_MODULE",
    "REPORT",
    "REPOSITORY",
    "SUITE",
    "Failed",
    "Missing",
]
