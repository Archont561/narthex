"""The paths every Python gate reads, named once."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

#: The package, repository-level examples and tests are all authored code;
#: `tools/` is this repository's automation -- the `narthex_repo` package --
#: held to the same standard because a broken tool is a broken gate.
ROOTS = ("packages/narthex/src", "packages/narthex-tools/src", "examples", "packages/narthex/tests", "packages/narthex-tools/tests", "tools")

#: The directory a gate does not read. A golden is not code: it is what a command
#: wrote, recorded so that a change is a diff -- and ``tests/golden/clients/cafe.py``
#: is a generated client, written by the generator to prove the generator's output.
#: Linting it would lint the thing under test, and every finding would be a finding
#: about the fixture instead of about this repository.
#:
#: It cannot be handled in ``.gitignore``: ``rude`` respects that file, but a golden
#: has to be committed, so ignoring it would mean not having it at all.
GOLDEN = "golden"


def python_files(repo_root: Path) -> list[str]:
    """Every Python file a gate reads, as paths relative to ``repo_root``.

    Expanded here rather than passed as directories because ``pyflakes`` has no
    exclude and takes a list of paths, so leaving a directory out has to happen
    before the list is handed over. ``rude`` reads the same list, which keeps the
    two gates looking at the same files.
    """
    found = sorted(path for root in ROOTS for path in (repo_root / root).rglob("*.py"))
    relative = (path.relative_to(repo_root) for path in found)
    return [str(path) for path in relative if GOLDEN not in path.parts]


#: The import root the layering contracts are read from, as a `PYTHONPATH` value.
LAYERS = "packages/narthex/src"
