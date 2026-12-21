"""Run the repository's checks one by one, and name every one that fails.

``crossgrain run check`` collapsed its depends into a single opaque step,
and the job log is out of reach for every consumer of this repository --
a red gate said only "exit code 1". This runs the same checks, in the
same order, each through crossgrain itself so per-task environments stay
crossgrain's own, and under GitHub Actions emits an annotation per failed
check carrying the tail of its output. Locally it is progress lines and
an exit code; the annotations are gated on GITHUB_ACTIONS.
"""

from __future__ import annotations

import os
import subprocess
import tomllib
from pathlib import Path

#: Where the checks are declared: the ``check-deps`` task of the root
#: manifest. The TOML stays the single list; this reads it.
CHECKS_TASK = "check-deps"


def checks_from(manifest: Path) -> list[str]:
    """Return the check task names declared under ``[tasks.check-deps]``, in order."""
    with manifest.open("rb") as handle:
        data = tomllib.load(handle)
    depends = data["tasks"][CHECKS_TASK]["depends"]
    return list(dict.fromkeys(depends))


def main() -> int:
    """Run every check in order, annotate the failures, and exit non-zero if any failed."""
    checks = checks_from(Path.cwd() / "crossgrain.toml")
    failed: list[str] = []
    for check in checks:
        done = subprocess.run(["crossgrain", "run", check], capture_output=True, text=True, check=False)
        out = f"{done.stdout or ''}{done.stderr or ''}"
        print(f"{'ok   ' if done.returncode == 0 else 'FAIL '}{check}")
        print(out, end="")
        if done.returncode != 0:
            failed.append(check)
            if os.environ.get("GITHUB_ACTIONS"):
                # TEMPORARY diagnostics: one annotation per failing check, built
                # around the first failure marker so a test panic is not drowned
                # by the manifest warnings that close cargo's output.
                lines = [line for line in out.splitlines() if line.strip()]
                idx = None
                for mark in ("panicked at", "failures:", "error[", "error:", "test result"):
                    idx = next((n for n, line in enumerate(lines) if mark in line), None)
                    if idx is not None:
                        break
                window = lines[idx : idx + 12] if idx is not None else lines[-12:]
                body = "%0A".join([f"GATE-DIAG {check} failed with exit {done.returncode}", *window])
                print(f"::error title=GATE-DIAG::{body}")
    summary = f"{len(checks) - len(failed)}/{len(checks)} checks passed"
    if failed:
        summary += f"; failed: {', '.join(failed)}"
    print(summary)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
