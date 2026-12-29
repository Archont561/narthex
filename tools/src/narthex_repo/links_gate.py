"""Check links, against the network when there is one and against the tree when there is not.

``lychee`` answers two questions that only look like one: whether every URL still
exists, and whether every relative link and ``#anchor`` in the tree resolves. The
second needs no network at all, and it is the one a checkout can answer on a
train -- but asked to do both without a network, the link check fails on the
external half alone, and a failure that says nothing about the tree hides the
failures that would.

``PIXI_OFFLINE`` is the same signal Pixi uses for "there is no network here", and
an environment that cannot install is an environment that cannot crawl either.
Set, the check runs ``--offline``: local files and anchors are verified, external
URLs are reported as skipped rather than failed, and CI -- which is online, and
does not set the variable -- keeps checking everything.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: Repo root: this module lives at tools/src/narthex_repo/.
ROOT = Path(__file__).resolve().parents[3]


def _offline(env: dict[str, str] | None = None) -> bool:
    """Whether this run may not reach the network, read the way Pixi writes the flag."""
    value = (env if env is not None else os.environ).get("PIXI_OFFLINE", "").strip().lower()
    return value not in ("", "0", "false")


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run the link check; the seam the tests replace."""
    return subprocess.run(command, cwd=ROOT, text=True, capture_output=True)


def _annotate(lines: list[str]) -> None:
    """Surface a failure where CI actually shows it (see rust_gate)."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for line in lines[-12:]:
            print(f"::error title=links::{line}")


def main(argv: list[str]) -> int:
    """Run ``lychee`` over the paths in ``argv``, offline when the run has no network."""
    if not argv:
        print("usage: links_gate.py <path>...", file=sys.stderr)
        return 2
    offline = _offline()
    command = ["lychee", *(["--offline"] if offline else []), *argv]
    if offline:
        print(
            "offline: local files and anchors are checked; external URLs are not verified in this run",
            file=sys.stderr,
        )
    done = _run(command)
    output = (done.stdout + done.stderr).splitlines()
    if output:
        print("\n".join(output))
    if done.returncode != 0:
        _annotate(output)
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
