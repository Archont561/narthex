"""Diff the two sides of the seam over the reference suite (task-37).

Every case in ``crates/narthex-core/tests/fixtures/pipeline/cases.json`` is run
twice -- through the PyO3 binding in-process, and through the Rust facade's own
``run_with`` in ``examples/conformance/src/bin/parity.rs`` -- and the harness
diffs the six channels the acceptance criteria name: the exit code, the
records, the two streams, the trace of what crossed, and the document the
declarations assemble.

Until task-71 the in-process side was the pure-Python engine, and the harness
judged a port against the implementation it replaced. That window is closed:
the Python engine is deleted, ``NARTHEX_ENGINE`` with it, and what the harness
compares now is the binding against the binary -- one core, two hosts. A
channel that differs still fails the run with both values printed, which is
what makes the result worth having when the host, not the core, is what
changed.

``--profile`` (task-40 AC#4) measures the fast paths over the same suite: the
binding in-process and the Rust binary, recording wall-clock per side and the
binary-vs-binding speedup to a reproducible report.

The report is deterministic: no timestamps, no durations, no absolute paths,
one digest per channel per case, so ``crossgrain run parity-check`` answers
with the same bytes on every machine -- which is what makes it reproducible
in CI rather than merely run there.

The harness is a small package: ``_core`` holds the differential and the CLI,
``_normalize`` the declaration-provenance normalization, ``_profile`` the
fast-path measurement, and ``_common`` the shared paths, exceptions and
fixture loader. The names below are re-exported so callers keep importing
``narthex_repo.parity`` as before.
"""

from __future__ import annotations

from ._common import (
    CHANNELS,
    DIFFERENCES,
    EXAMPLE,
    EXAMPLE_CRATE,
    REFERENCE_MODULE,
    REPORT,
    REPOSITORY,
    SUITE,
    Failed,
    Missing,
)
from ._core import (
    build_report,
    canonical,
    digest,
    load_differences,
    main,
    reference,
    rust,
)
from ._normalize import NORMALIZATION_SCOPES, NORMALIZATIONS, strip_locations
from ._profile import profile

__all__ = [
    "CHANNELS",
    "DIFFERENCES",
    "EXAMPLE",
    "EXAMPLE_CRATE",
    "REFERENCE_MODULE",
    "REPORT",
    "REPOSITORY",
    "SUITE",
    "Failed",
    "Missing",
    "NORMALIZATIONS",
    "NORMALIZATION_SCOPES",
    "build_report",
    "canonical",
    "digest",
    "load_differences",
    "main",
    "profile",
    "reference",
    "rust",
    "strip_locations",
]
