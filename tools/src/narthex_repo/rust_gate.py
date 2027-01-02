"""Run one cargo gate leg, and name it -- with its tail -- when it fails.

CI's job logs are out of reach for every consumer of this repository, so a
failed leg emits ``::error::`` annotations, the channel that survives,
carrying the leg's name and the last lines of its output. Gated on
``GITHUB_ACTIONS``: locally the task is cargo with a passthrough.

The vocabulary is the workspace's cargo surface: ``fmt``, ``clippy`` and
``test`` are single invocations of the committed ``Cargo.lock``; ``features``
tests the metacrate with no defaults, with only ``cli``, and with only
``macros``; ``lock`` regenerates that lock and fails when the committed copy
has drifted;
``lock-generate`` rewrites it for the workflow that publishes the artifact;
``coverage`` runs the environment's ``cargo-llvm-cov`` and leaves lcov where
the gitignore already keeps it; ``strata`` restores the pinned
``cargo-strata`` with Cargo and checks the crate dependency contract in
``strata.toml``; ``audit`` runs the environment's ``cargo-audit`` and sweeps
the lock against the RustSec advisories; ``deny`` runs the environment's
``cargo-deny`` and checks the dependency policy in ``deny.toml`` -- licenses,
bans and sources, never advisories, which are ``audit``'s alone (security.yml
is where both run).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

#: Single-invocation legs of the gate.
SIMPLE_LEGS: dict[str, list[str]] = {
    "fmt": ["cargo", "fmt", "--all", "--", "--check"],
    "clippy": ["cargo", "clippy", "--locked", "--workspace", "--all-targets", "--", "-D", "warnings"],
    "test": ["cargo", "test", "--locked", "--workspace"],
    "lock-generate": ["cargo", "generate-lockfile"],
}

#: The metacrate's non-default feature modes. Each test invocation also checks
#: its integration tests, required-feature examples and doctests.
FEATURE_MATRIX: tuple[tuple[str, ...], ...] = (
    ("--no-default-features",),
    ("--no-default-features", "--features", "cli"),
    ("--no-default-features", "--features", "macros"),
    ("--no-default-features", "--features", "session"),
)

#: Every leg ``main`` accepts: the simple ones plus the composed ones.
ALL_LEGS: tuple[str, ...] = (*SIMPLE_LEGS, "features", "lock", "coverage", "strata", "audit", "deny")

#: Where coverage lands: under ``coverage/``, which .gitignore already carries.
COVERAGE_OUTPUT = Path("coverage/rust/lcov.info")

#: The dependency-contract checker is restored with Cargo rather than Pixi:
#: conda-forge does not publish cargo-strata. Keep the crate version here so
#: the Cargo restore remains reproducible.
CARGO_STRATA_VERSION = "0.5.2"


def _annotate(leg: str, title: str, lines: list[str]) -> None:
    """Emit one ``::error::`` per line under GitHub Actions; nothing locally."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    print(f"::error title={title}::{lines[0]}" if lines else f"::error title={title}::{leg} failed")
    for line in lines[1:]:
        print(f"::error title={title}::{line}")


def _run(leg: str, cmd: list[str]) -> int:
    """Run one cargo command, print its output, and annotate its failure."""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        message = f"{cmd[0]} is not on PATH"
        print(f"{leg}: {message}", file=sys.stderr)
        return 127
    out = f"{done.stdout or ''}{done.stderr or ''}"
    print(out, end="")
    if done.returncode != 0:
        tail = [line for line in out.splitlines() if line.strip()][-15:]
        _annotate(leg, leg, [f"{' '.join(cmd)} failed with exit {done.returncode}", *tail])
    return done.returncode


def _features() -> int:
    """Test the metacrate's library-only, cli-only and macros-only modes."""
    for features in FEATURE_MATRIX:
        code = _run(
            "features",
            ["cargo", "test", "--locked", "-p", "narthex", *features],
        )
        if code != 0:
            return code
    return 0


def _lock() -> int:
    """Require a tracked lock, regenerate it, then fail if the committed copy has drifted."""
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "--", "Cargo.lock"], capture_output=True, check=False)
    if tracked.returncode != 0:
        print("Cargo.lock is not tracked; commit the artifact the cargo-lock workflow publishes")
        _annotate("lock", "lock", ["Cargo.lock is not tracked: commit the artifact the cargo-lock workflow publishes"])
        return 1
    code = _run("lock", SIMPLE_LEGS["lock-generate"])
    if code != 0:
        return code
    drift = subprocess.run(["git", "diff", "--quiet", "--", "Cargo.lock"], check=False)
    if drift.returncode != 0:
        print("Cargo.lock does not match the manifests; run `crossgrain run rust-lock-generate` and commit it")
        _annotate("lock", "lock", ["Cargo.lock is stale: the manifests resolve differently than the committed lock"])
        return 1
    print("Cargo.lock matches the manifests")
    return 0


def _coverage() -> int:
    """Write the lcov report with the environment's cargo-llvm-cov."""
    COVERAGE_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    return _run("coverage", ["cargo", "llvm-cov", "--workspace", "--lcov", "--output-path", str(COVERAGE_OUTPUT)])


def _strata() -> int:
    """Restore the pinned cargo-strata with Cargo, then check the dependency contract."""
    if shutil.which("cargo-strata") is None:
        install = ["cargo", "install", "cargo-strata", "--version", CARGO_STRATA_VERSION, "--locked"]
        code = _run("strata", install)
        if code != 0:
            return code
    return _run("strata", ["cargo", "strata", "check"])


def _audit() -> int:
    """Sweep the committed lock with the environment's cargo-audit."""
    return _run("audit", ["cargo", "audit"])


def _deny() -> int:
    """Check the policy in deny.toml with the environment's cargo-deny."""
    # Policy only. Advisories are rust-audit's, and security.yml is the one
    # place either of them runs.
    return _run("deny", ["cargo", "deny", "check", "licenses", "bans", "sources"])


def main(argv: list[str]) -> int:
    """Run the leg ``argv[0]``, annotate its failure under GitHub Actions, and exit as cargo did."""
    leg = argv[0] if len(argv) == 1 else None
    if leg is None or leg not in ALL_LEGS:
        print(f"rust-gate: expected one of {', '.join(sorted(ALL_LEGS))}", file=sys.stderr)
        return 2
    if leg == "features":
        return _features()
    if leg == "lock":
        return _lock()
    if leg == "coverage":
        return _coverage()
    if leg == "strata":
        return _strata()
    if leg == "audit":
        return _audit()
    if leg == "deny":
        return _deny()
    return _run(leg, SIMPLE_LEGS[leg])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
