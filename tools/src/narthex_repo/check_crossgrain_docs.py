"""Check Crossgrain-generated package documentation for staleness: the entry point.

The check itself is the app's ``docs-check`` command, which takes Crossgrain
as a ``Depends`` port; this module is what ``python -m
narthex_repo.check_crossgrain_docs`` runs for the package manifests' docs-check
tasks. ``has_changes`` is re-exported here because that is where the tests
have always read it.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from narthex_repo.app import app
from narthex_repo.commands.docs import has_changes  # re-exported for the tests

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = ["has_changes", "main"]


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``docs-check`` for each named project; nonzero when any one fails."""
    projects = list(sys.argv[1:] if argv is None else argv)
    if not projects:
        print("usage: python -m narthex_repo.check_crossgrain_docs <project> [<project> ...]", file=sys.stderr)
        return 2
    failed = False
    for project in projects:
        code, _ = app.invoke(["docs-check", project], stdout=sys.stdout, stderr=sys.stderr, stdin=sys.stdin)
        failed = failed or code != 0
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
