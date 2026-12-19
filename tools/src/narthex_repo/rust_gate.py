"""Run one cargo gate leg, and name it -- with its tail -- when it fails.

CI's job logs are out of reach for every consumer of this repository, so a
failed leg emits ``::error::`` annotations, the channel that survives,
carrying the leg's name and the last lines of its output. Gated on
``GITHUB_ACTIONS``: locally the task is cargo with a passthrough.
"""

from __future__ import annotations

import os
import subprocess
import sys

#: The gate's three legs (``crossgrain.toml``), as subcommands of this module.
LEGS: dict[str, list[str]] = {
    "fmt": ["cargo", "fmt", "--all", "--", "--check"],
    "clippy": ["cargo", "clippy", "--workspace", "--all-targets", "--", "-D", "warnings"],
    "test": ["cargo", "test", "--workspace"],
}


def main(argv: list[str]) -> int:
    """Run the leg ``argv[0]``, annotate its failure under GitHub Actions, and exit as cargo did."""
    leg = argv[0] if len(argv) == 1 else None
    if leg is None or leg not in LEGS:
        print(f"rust-gate: expected one of {', '.join(sorted(LEGS))}", file=sys.stderr)
        return 2
    try:
        done = subprocess.run(LEGS[leg], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        print("rust-gate: cargo is not on PATH", file=sys.stderr)
        return 127
    out = f"{done.stdout or ''}{done.stderr or ''}"
    print(out, end="")
    if done.returncode != 0 and os.environ.get("GITHUB_ACTIONS"):
        tail = [line for line in out.splitlines() if line.strip()][-15:]
        print(f"::error title=rust-{leg}::cargo {leg} failed with exit {done.returncode}")
        for line in tail:
            print(f"::error title=rust-{leg}::{line}")
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
