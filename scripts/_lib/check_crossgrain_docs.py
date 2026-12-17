"""Fail when Crossgrain-generated package documentation is stale.

Crossgrain's project-docs command provides a read-only ``--dry-run`` but no
check mode. This helper treats the diff from that dry-run as the freshness
signal while leaving the files untouched.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = ("narthex", "narthex-tools")
_DIFF_HEADER = re.compile(r"(?m)^(?:---|\+\+\+) ")


def has_changes(output: str) -> bool:
    """Return whether Crossgrain's dry-run output contains a file diff."""
    return _DIFF_HEADER.search(output) is not None


def check_project(project: str) -> bool:
    """Check one project's README and AGENTS without writing either file."""
    try:
        result = subprocess.run(
            ["crossgrain", "project", "docs", project, "--dry-run"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        print(f"Could not check Crossgrain docs for {project}: {exc}", file=sys.stderr)
        return False

    output = result.stdout + result.stderr
    if result.returncode:
        print(f"Crossgrain docs check failed for {project}:", file=sys.stderr)
        if output:
            print(output, file=sys.stderr, end="" if output.endswith("\n") else "\n")
        return False
    if has_changes(output):
        print(f"Crossgrain-generated docs are stale for {project}; run its docs-generate task.", file=sys.stderr)
        if output:
            print(output, file=sys.stderr, end="" if output.endswith("\n") else "\n")
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    """Check the requested Crossgrain projects, returning nonzero for stale docs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="+", choices=PROJECTS, help="Crossgrain project names to check")
    args = parser.parse_args(argv)
    passed = True
    for project in args.projects:
        passed = check_project(project) and passed
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
