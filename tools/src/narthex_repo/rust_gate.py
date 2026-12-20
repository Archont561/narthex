"""Run one cargo gate leg, and name it -- with its tail -- when it fails.

CI's job logs are out of reach for every consumer of this repository, so a
failed leg emits ``::error::`` annotations, the channel that survives,
carrying the leg's name and the last lines of its output. Gated on
``GITHUB_ACTIONS``: locally the task is cargo with a passthrough.

The vocabulary is the workspace's cargo surface: ``fmt``, ``clippy`` and
``test`` are single invocations of the committed ``Cargo.lock``; ``lock``
regenerates that lock and fails when the committed copy has drifted;
``lock-generate`` rewrites it for the workflow that publishes the artifact;
``coverage`` runs the pinned ``cargo-llvm-cov`` and leaves lcov where the
gitignore already keeps it; ``strata`` installs the pinned ``cargo-strata``
and checks the crate dependency contract in ``strata.toml``; ``audit`` installs
the pinned ``cargo-audit`` and sweeps the lock against the RustSec advisories;
``deny`` installs the pinned ``cargo-deny`` and checks the dependency policy
in ``deny.toml`` -- licenses, bans and sources, never advisories, which are
``audit``'s alone (security.yml is where both run).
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

#: Every leg ``main`` accepts: the simple ones plus the composed ones.
ALL_LEGS: tuple[str, ...] = (*SIMPLE_LEGS, "lock", "coverage", "strata", "audit", "deny")

#: Where coverage lands: under ``coverage/``, which .gitignore already carries.
COVERAGE_OUTPUT = Path("coverage/rust/lcov.info")

#: The coverage tool, pinned the way a lock pins a crate.
CARGO_LLVM_COV_VERSION = "0.9.4"

#: The dependency-contract checker, pinned the same way. 0.5.2 is the newest
#: version crates.io has: the README's CI example names 0.7.1, which was
#: never published.
CARGO_STRATA_VERSION = "0.5.2"

#: The advisory sweeper, pinned the same way.
CARGO_AUDIT_VERSION = "0.23.0"

#: The dependency-policy checker, pinned the same way. Licenses, bans and
#: sources only -- advisories stay with the sweeper above.
CARGO_DENY_VERSION = "0.20.2"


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
    """Install the pinned cargo-llvm-cov when absent, then write the lcov report."""
    if shutil.which("cargo-llvm-cov") is None:
        install = ["cargo", "install", "cargo-llvm-cov", "--version", CARGO_LLVM_COV_VERSION, "--locked"]
        code = _run("coverage", install)
        if code != 0:
            return code
    COVERAGE_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    return _run("coverage", ["cargo", "llvm-cov", "--workspace", "--lcov", "--output-path", str(COVERAGE_OUTPUT)])


def _strata() -> int:
    """Install the pinned cargo-strata when absent, then check the dependency contract."""
    if shutil.which("cargo-strata") is None:
        install = ["cargo", "install", "cargo-strata", "--version", CARGO_STRATA_VERSION, "--locked"]
        code = _run("strata", install)
        if code != 0:
            return code
    return _run("strata", ["cargo", "strata", "check"])


def _audit() -> int:
    """Install the pinned cargo-audit when absent, then sweep the committed lock."""
    if shutil.which("cargo-audit") is None:
        # cargo-audit's tree builds aws-lc-sys, whose C objects call glibc 2.38+
        # symbols the conda toolchain's default rust-lld link path does not
        # resolve; the system cc links against the runner's own libc and does.
        install = [
            "cargo",
            "--config",
            'target.x86_64-unknown-linux-gnu.linker="cc"',
            "install",
            "cargo-audit",
            "--version",
            CARGO_AUDIT_VERSION,
            "--locked",
        ]
        code = _run("audit", install)
        if code != 0:
            return code
    return _run("audit", ["cargo", "audit"])


def _deny() -> int:
    """Install the pinned cargo-deny when absent, then check the policy in deny.toml."""
    if shutil.which("cargo-deny") is None:
        install = ["cargo", "install", "cargo-deny", "--version", CARGO_DENY_VERSION, "--locked"]
        code = _run("deny", install)
        if code != 0:
            return code
    # Policy only. Advisories are rust-audit's, and security.yml is the one
    # place either of them runs.
    return _run("deny", ["cargo", "deny", "check", "licenses", "bans", "sources"])


def main(argv: list[str]) -> int:
    """Run the leg ``argv[0]``, annotate its failure under GitHub Actions, and exit as cargo did."""
    leg = argv[0] if len(argv) == 1 else None
    if leg is None or leg not in ALL_LEGS:
        print(f"rust-gate: expected one of {', '.join(sorted(ALL_LEGS))}", file=sys.stderr)
        return 2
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
