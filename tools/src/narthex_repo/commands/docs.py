"""``docs-check``: fail when Crossgrain-generated package documentation is stale.

Crossgrain's project-docs command provides a read-only ``--dry-run`` but no
check mode. This command treats the diff from that dry-run as the freshness
signal while leaving the files untouched -- and it asks for the run through
``Depends(get_crossgrain)``, so a test hands it a port that says whatever a
test needs.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from narthex import Argument, CommandGroup, Depends, NarthexError, UsageError
from narthex_repo.ports import CrossgrainPort
from narthex_repo.providers.crossgrain import get_crossgrain

group: CommandGroup[Any] = CommandGroup("docs")

#: The Crossgrain projects whose generated documentation this repository owns.
PROJECTS = ("narthex", "narthex-tools")
_DIFF_HEADER = re.compile(r"(?m)^(?:---|\+\+\+) ")


def has_changes(output: str) -> bool:
    """Whether Crossgrain's dry-run output contains a file diff."""
    return _DIFF_HEADER.search(output) is not None


@group.cmd("docs-check")
def docs_check(
    project: Annotated[str, Argument(help="The Crossgrain project whose generated docs are checked")],
    crossgrain: CrossgrainPort = Depends(get_crossgrain),
) -> None:
    """Fail when Crossgrain-generated package documentation is stale."""
    if project not in PROJECTS:
        raise UsageError(f"unknown project {project!r}; expected one of: {', '.join(PROJECTS)}")
    docs = crossgrain.project_docs(project)
    if docs.returncode:
        raise NarthexError(f"Crossgrain docs check failed for {project}:\n{docs.output}")
    if has_changes(docs.output):
        raise NarthexError(f"Crossgrain-generated docs are stale for {project}; run its docs-generate task.\n{docs.output}")
