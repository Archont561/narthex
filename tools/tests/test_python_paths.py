"""The Python lint tasks cover package, examples and repository automation."""

from __future__ import annotations

from pathlib import Path

from narthex_repo._paths import GOLDEN, ROOTS, python_files

ROOT = Path(__file__).resolve().parents[2]


def test_python_lint_paths_cover_every_root() -> None:
    """The source, examples, tests and tools all enter the shared lint path list."""
    paths = set(python_files(ROOT))

    for root in ROOTS:
        assert any(path.startswith(f"{root}/") for path in paths), f"no Python files collected from {root}"


def test_generated_golden_code_is_not_linted() -> None:
    """Generated client fixtures are output contracts, not authored Python."""
    assert all(GOLDEN not in Path(path).parts for path in python_files(ROOT))
