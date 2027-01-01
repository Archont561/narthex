"""Diff the two implementations over the reference suite (task-37).

The point of moving the engine to Rust is that it behaves exactly like the
Python reference, and that is demonstrated rather than assumed: every case in
``crates/narthex-core/tests/fixtures/pipeline/cases.json`` is run through the
in-process reference engine -- selected by ``NARTHEX_ENGINE`` (task-40) -- and
through the Rust facade's own ``run_with`` in
``examples/conformance/src/bin/parity.rs``; the harness then diffs the six
channels the acceptance criteria name -- the exit code, the records, the two
streams, the trace of what crossed, and the document the declarations
assemble.

``NARTHEX_ENGINE`` (task-40) selects which engine this harness drives its
in-process reference side with: ``python`` drives the pure-Python oracle
through ``engine.drive`` (the default -- the differential judges the
implementation against the oracle); ``rust`` drives the native engine
in-process through ``run_native`` (the public native path), so the same
differential can validate the native engine against the Rust binary rather
than against the Python oracle. This selector is a transition mechanism for
this harness -- the one place both engines legitimately coexist during the
cutover -- not a production fallback: the public ``App``/testing/console
paths stay native-only (TASK-80, decision-28), and TASK-71 removes this
selector and the pure-Python engine together when the parity window closes.

``--profile`` (task-40 AC#4) measures the fast paths over the same suite:
the pure-Python oracle, the native engine in-process, and the Rust binary,
recording wall-clock per engine and the native-vs-python speedup to a
reproducible report.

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
    ENGINE_FLAG,
    ENGINES,
    build_report,
    canonical,
    digest,
    load_differences,
    main,
    reference,
    rust,
    select_engine,
)
from ._normalize import NORMALIZATION_SCOPES, NORMALIZATIONS, strip_locations
from ._profile import profile

__all__ = [
    "CHANNELS",
    "DIFFERENCES",
    "ENGINES",
    "ENGINE_FLAG",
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
    "select_engine",
    "strip_locations",
]
