"""The fast-path performance measurement (task-40 AC#4).

Times the same suite twice -- the binding in-process (per case, the fast path
Python consumers use) and the Rust binary (one ``cargo run``, total) -- and
answers a deterministic report: wall-clock per side, per-case where it is
observable, and the binary-vs-binding speedup.

The report is deterministic in structure -- same keys, sorted, no timestamps,
no absolute paths -- though the durations themselves are machine-dependent,
which is what a performance measurement is. The ``profile`` entry warms each
side first, so what is measured is the steady state rather than first-run
import and build cost.

The pure-Python oracle was the third side until task-71 deleted it; the
number it anchored -- how much faster the native path is than Python -- is
now a fact of the past, recorded in that task rather than measured here.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ._common import REPOSITORY, SUITE, reference_module


def _profile_cases() -> tuple[dict[str, dict[str, Any]], dict[str, float], float]:
    """Run every case through the binding, timing each; answer artifacts, per-case, total.

    Timed case by case so the report can name where the time goes. The binary
    side is a single ``cargo run`` and is timed as a whole -- its per-case split
    is not observable from outside.
    """
    import asyncio
    import time

    from narthex.runtime.native import drive as native_drive

    fixture = reference_module()
    artifacts: dict[str, dict[str, Any]] = {}
    per_case: dict[str, float] = {}
    total = 0.0
    for case in fixture.cases():
        start = time.perf_counter()
        fixture.trace.clear()
        host = fixture.ScriptedHost(case.host)
        code, records = asyncio.run(
            native_drive(case.app, case.argv, host=host, env=case.env, cwd=Path(".")),
        )
        expected = {
            "exit_code": code,
            "records": records,
            "stdout": host.stdout.getvalue(),
            "stderr": host.stderr.getvalue(),
            "trace": list(fixture.trace),
        }
        elapsed = time.perf_counter() - start
        total += elapsed
        per_case[case.name] = round(elapsed, 6)
        artifacts[case.name] = {
            "name": case.name,
            "document": case.app.document(base=REPOSITORY),
            **expected,
        }
    return artifacts, per_case, total


def _profile_report(
    native_total: float,
    rust_total: float,
    native_per_case: dict[str, float],
    case_count: int,
) -> dict[str, Any]:
    """The profile report's deterministic shape, from the two measured totals."""

    def ratio(numerator: float, denominator: float) -> float | None:
        return round(numerator / denominator, 3) if denominator else None

    return {
        "suite": str(SUITE.relative_to(REPOSITORY)).replace(os.sep, "/"),
        "cases": case_count,
        "engines": {
            "rust-native-in-process": {
                "total_seconds": round(native_total, 6),
                "per_case_seconds": native_per_case,
            },
            "rust-binary": {"total_seconds": round(rust_total, 6)},
        },
        # The binding's wall-clock over the binary's: above one the binding is the
        # faster road, below one the binary is. Both sides run the same core, so
        # what separates them is the host's startup, not the pipeline.
        "speedup": {"native_vs_binary": ratio(rust_total, native_total)},
    }


def profile() -> dict[str, Any]:
    """Measure the fast paths over the suite and answer a reproducible report.

    Times two runs of the same suite: the binding in-process and the Rust
    binary (``cargo run``). The first call to each side warms the import and
    the build, so what is measured is the steady state rather than first-run
    cost.
    """
    import time

    # Warm up: first-run import and cargo build are not what the report measures.
    # Imported here, not at module scope: the core's runners live in the sibling
    # ``_core`` module, which imports ``profile`` from this one, so the
    # dependency is resolved at call time to keep the import graph acyclic.
    from ._core import _native_reference, rust

    _native_reference()
    rust()

    _, native_per_case, native_total = _profile_cases()
    # The binary side is timed as one cargo run; its per-case split is not
    # observable from outside, so only its total is recorded.
    start = time.perf_counter()
    rust()
    rust_total = time.perf_counter() - start
    return _profile_report(native_total, rust_total, native_per_case, len(native_per_case))


__all__ = ["profile"]
