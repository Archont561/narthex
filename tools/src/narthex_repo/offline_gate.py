"""Build the workspace offline, from the Isolock profile alone.

The Rust toolchain is not a seed and does not need to be: ``pixi.lock``
pins ``rust`` and ``rust-std``, Isolock verifies those artifacts like every
other member of the closure, and the materialized profile carries ``cargo``
and ``rustc`` in its own ``bin``. Seeds are standalone bootstrap binaries
(Isolock, Pixi); a compiler is not standalone -- it ships with its standard
library, linker inputs and python for build scripts, which is exactly what
the profile materializes.

What breaks the illusion of self-containment is the activation: it exports
``RUSTC`` at the Pixi environment (the same conda bytes, verified by Pixi
rather than by Isolock) and puts that environment on ``PATH``. This leg
rewrites both against the profile, so a green run proves the toolchain
needs nothing outside verified storage: ``cargo build --locked --offline``
with every dependency resolved from the vendored closure.

Run it after ``isolock sync``: ``crossgrain run isolock-offline``. Like the
advisory sweeps it is not part of the gate -- it needs materialized state a
fresh checkout does not have -- and a failed leg emits ``::error::``
annotations carrying its name and the tail of cargo's output, the channel
that survives CI's unreachable job logs.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: Repo root: this module lives at tools/src/narthex_repo/.
ROOT = Path(__file__).resolve().parents[3]

#: Where ``isolock sync`` leaves the activation for the default profile.
ACTIVATION = ROOT / ".isolock" / "activate" / "dev-linux-64"

#: The proof itself: locked, offline, whole workspace.
BUILD: list[str] = ["build", "--locked", "--offline", "--workspace"]


def _annotate(leg: str, lines: list[str]) -> None:
    """Surface a failure where CI actually shows it (see rust_gate)."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for line in lines[-12:]:
            print(f"::error title={leg}::{line}")


def _activation_env(activation: Path) -> dict[str, str] | None:
    """Parse ``export KEY='value'`` lines out of an activation script.

    ``isolock sync`` writes the file at the fixed path as a one-line
    pointer (``. '<generation>/activate'``); the exports live in the
    generation it names, so follow it before parsing.
    """
    if not activation.is_file():
        return None
    text = activation.read_text()
    stripped = text.lstrip()
    if stripped.startswith(". ") or stripped.startswith("source "):
        pointed = stripped.split(None, 1)[1].strip().strip("'\"")
        if not Path(pointed).is_file():
            return None
        text = Path(pointed).read_text()
    env: dict[str, str] = {}
    for line in text.splitlines():
        if not line.startswith("export ") or "=" not in line:
            continue
        key, _, value = line[len("export ") :].partition("=")
        env[key] = value.strip().strip("'\"")
    return env


def _profile_env(env: dict[str, str]) -> dict[str, str] | None:
    """Rewrite an activation environment to depend on the profile only.

    Drops Pixi from ``PATH`` and points ``RUSTC`` at the profile's own
    ``rustc`` -- the same toolchain bytes Isolock verified, rather than the
    copy Pixi installed.
    """
    cargo_home = env.get("CARGO_HOME")
    if not cargo_home:
        return None
    profile_bin = Path(cargo_home).parent / "bin"
    if not (profile_bin / "cargo").is_file() or not (profile_bin / "rustc").is_file():
        return None
    profile_env = dict(env)
    profile_env["RUSTC"] = str(profile_bin / "rustc")
    profile_env["PATH"] = os.pathsep.join([str(profile_bin), "/usr/bin", "/bin"])
    return profile_env


def main(argv: list[str]) -> int:
    if argv != ["offline"]:
        print("usage: offline_gate.py offline", file=sys.stderr)
        return 2
    env = _activation_env(ACTIVATION)
    if env is None:
        print(
            f"no activation at {ACTIVATION} -- run `isolock fetch && isolock sync` first",
            file=sys.stderr,
        )
        return 127
    profile_env = _profile_env(env)
    if profile_env is None:
        _annotate("isolock-offline", ["activation has no usable profile toolchain"])
        return 127
    cargo = Path(profile_env["RUSTC"]).parent / "cargo"
    done = subprocess.run(
        [str(cargo), *BUILD],
        cwd=ROOT,
        env={**os.environ, **profile_env},
        text=True,
        capture_output=True,
    )
    if done.returncode != 0:
        tail = (done.stdout + done.stderr).splitlines()
        _annotate("isolock-offline", tail)
        print("\n".join(tail[-12:]))
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
