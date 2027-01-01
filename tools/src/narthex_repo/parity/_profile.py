"""The fast-path performance measurement (task-40 AC#4).

Times the same suite through three engines -- the pure-Python oracle
(in-process, per case), the native engine in-process (per case, the fast path
Python consumers use), and the Rust binary (one ``cargo run``, total) -- and
answers a deterministic report: wall-clock per engine, per-case where it is
observable, and the native-vs-python, binary-vs-python, and native-vs-binary
speedups.

The report is deterministic in structure -- same keys, sorted, no timestamps,
no absolute paths -- though the durations themselves are machine-dependent,
which is what a performance measurement is. The ``profile`` entry warms each
engine first, so what is measured is the steady state rather than first-run
import and build cost.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ._common import REPOSITORY, SUITE, reference_module


def _profile_cases(engine: str) -> tuple[dict[str, dict[str, Any]], dict[str, float], float]:
    """Run every case through ``engine``, timing each; answer artifacts, per-case, total.

    The two in-process engines are timed case by case so the report can name
    where the time goes; the binary side is a single ``cargo run`` and is timed
    as a whole (its per-case split is not observable from outside).
    """
    import asyncio
    import time

    fixture = reference_module()
    artifacts: dict[str, dict[str, Any]] = {}
    per_case: dict[str, float] = {}
    total = 0.0
    for case in fixture.cases():
        start = time.perf_counter()
        if engine == "rust":
            from narthex.runtime.native import drive as native_drive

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
            document = case.app.document(base=REPOSITORY)
        else:
            ran = case.run()
            expected = ran["expected"]
            document = ran["document"]
        elapsed = time.perf_counter() - start
        total += elapsed
        per_case[case.name] = round(elapsed, 6)
        artifacts[case.name] = {"name": case.name, "document": document, **expected}
    return artifacts, per_case, total


def _profile_report(
    python_total: float,
    native_total: float,
    rust_total: float,
    python_per_case: dict[str, float],
    native_per_case: dict[str, float],
    case_count: int,
) -> dict[str, Any]:
    """The profile report's deterministic shape, from three measured totals."""

    def ratio(numerator: float, denominator: float) -> float | None:
        return round(numerator / denominator, 3) if denominator else None

    return {
        "suite": str(SUITE.relative_to(REPOSITORY)).replace(os.sep, "/"),
        "cases": case_count,
        "engines": {
            "python": {"total_seconds": round(python_total, 6), "per_case_seconds": python_per_case},
            "rust-native-in-process": {
                "total_seconds": round(native_total, 6),
                "per_case_seconds": native_per_case,
            },
            "rust-binary": {"total_seconds": round(rust_total, 6)},
        },
        "speedup": {
            "native_vs_python": ratio(python_total, native_total),
            "binary_vs_python": ratio(python_total, rust_total),
            "native_vs_binary": ratio(rust_total, native_total),
        },
    }


def profile() -> dict[str, Any]:
    """Measure the fast paths over the suite and answer a reproducible report.

    Times three runs of the same suite: the pure-Python oracle (in-process),
    the native engine in-process, and the Rust binary (``cargo run``). The
    first call to each engine warms the import and the build, so what is
    measured is the steady state rather than first-run cost.
    """
    import time

    # Warm up: first-run import and cargo build are not what the report measures.
    # Imported here, not at module scope: the core's engine runners live in the
    # sibling ``_core`` module, which imports ``profile`` from this one, so the
    # dependency is resolved at call time to keep the import graph acyclic.
    from ._core import _native_reference, _python_reference, rust

    _python_reference()
    _native_reference()
    rust()

    _, python_per_case, python_total = _profile_cases("python")
    _, native_per_case, native_total = _profile_cases("rust")
    # The binary side is timed as one cargo run; its per-case split is not
    # observable from outside, so only its total is recorded.
    start = time.perf_counter()
    rust()
    rust_total = time.perf_counter() - start
    return _profile_report(
        python_total,
        native_total,
        rust_total,
        python_per_case,
        native_per_case,
        len(python_per_case),
    )


__all__ = ["profile"]
