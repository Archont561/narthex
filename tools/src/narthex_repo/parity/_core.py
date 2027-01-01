"""The differential core: run both hosts, compare, and answer a report.

Every case in ``crates/narthex-core/tests/fixtures/pipeline/cases.json`` is
run twice: in-process through the binding
(``narthex.runtime.native.drive``) and through the Rust binary
(``examples/conformance/src/bin/parity.rs``); the harness then diffs the six
channels the acceptance criteria name: the exit code, the records, both
streams, the trace of what crossed, and the document the declarations
assemble.

The Python oracle that this harness compared against until task-71 is gone,
by design: the differential judged a port against the engine it replaced, and
that engine no longer exists. What is left is the seam -- the same Rust core
reached through the PyO3 binding and through its own binary -- where a
difference means the binding and the binary disagree about one case.

What is not compared is recorded: ``conformance/known-differences.json``
carries one entry per normalization the harness applies, each with its reason,
and the harness fails on an entry no case needed -- a difference that stopped
existing is recorded as gone, not kept as folklore. A channel that differs for
a case no entry covers fails the run with both values printed.

The report is deterministic: no timestamps, no durations, no absolute paths,
one digest per channel per case, so ``crossgrain run parity-check`` answers
with the same bytes on every machine -- which is what makes it reproducible
in CI rather than merely run there.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Sequence

from ._common import (
    CHANNELS,
    DIFFERENCES,
    EXAMPLE,
    EXAMPLE_CRATE,
    REPORT,
    REPOSITORY,
    SUITE,
    Failed,
    Missing,
    reference_module,
)
from ._normalize import NORMALIZATION_SCOPES, NORMALIZATIONS
from ._profile import profile


def _native_reference() -> dict[str, dict[str, Any]]:
    """Run every case through the binding in-process and answer what it produced.

    This is ``Case.run``'s own road -- the fixture's scripted host, the fixture's
    ``trace`` -- so the channels are the ones the Rust stage runner replays. The
    binary side runs the same core with its own host, which is what makes the
    comparison a statement about the seam rather than about the core.
    """
    import asyncio

    from narthex.runtime.native import drive as native_drive

    if importlib.util.find_spec("narthex_native") is None:
        raise Missing("narthex_native is not built: run `maturin develop` for the native in-process engine")

    fixture = reference_module()
    artifacts: dict[str, dict[str, Any]] = {}
    for case in fixture.cases():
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
        name = case.name
        artifacts[name] = {
            "name": name,
            "document": case.app.document(base=REPOSITORY),
            **expected,
        }
    return artifacts


def reference() -> dict[str, dict[str, Any]]:
    """Every case's answer from the binding -- the in-process side of the seam."""
    return _native_reference()


def rust() -> dict[str, dict[str, Any]]:
    """Run every case through the Rust implementation and answer what it produced."""
    cargo = shutil.which("cargo")
    if cargo is None:
        raise Missing("cargo is not on PATH: the Rust side cannot be run")
    done = subprocess.run(
        [cargo, "run", "--quiet", "--locked", "-p", EXAMPLE_CRATE, "--bin", EXAMPLE, "--", str(SUITE)],
        capture_output=True,
        text=True,
        check=False,
        cwd=REPOSITORY,
    )
    if done.returncode != 0:
        tail = "\n".join(line for line in (done.stderr or "").splitlines() if line.strip())[-2000:]
        raise Failed(f"the Rust example exited {done.returncode}:\n{tail}")
    try:
        payload = json.loads(done.stdout)
    except json.JSONDecodeError as error:
        raise Failed(f"the Rust example did not answer with JSON: {error}") from error
    return {case["name"]: case for case in payload["cases"]}


def canonical(value: Any) -> str:
    """One text for one value, independent of key order and of whitespace."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def digest(value: Any) -> str:
    """The report's per-channel fingerprint: what both sides agreed on."""
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def load_differences(path: Path = DIFFERENCES) -> list[dict[str, Any]]:
    """The recorded differences, each one checked against the harness's own set."""
    data = json.loads(path.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = list(data.get("differences", []))
    for entry in entries:
        missing = sorted({"id", "kind", "channel", "reason"} - entry.keys())
        if missing:
            raise ValueError(f"{path}: a difference is missing {', '.join(missing)}")
        if entry["kind"] not in NORMALIZATIONS:
            raise ValueError(f"{path}: {entry['id']} names an unknown kind {entry['kind']!r}")
        if entry["channel"] not in CHANNELS:
            raise ValueError(f"{path}: {entry['id']} names an unknown channel {entry['channel']!r}")
    return entries


def _normalize(
    want: dict[str, Any],
    got: dict[str, Any],
    differences: Sequence[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any], set[str]]:
    """Apply every recorded difference to both sides; answer which ones changed a byte."""
    applied: set[str] = set()
    want_norm = dict(want)
    got_norm = dict(got)
    for entry in differences:
        channel = entry["channel"]
        if channel not in want_norm or channel not in got_norm:
            continue
        apply = NORMALIZATIONS[entry["kind"]]
        before = (canonical(want_norm[channel]), canonical(got_norm[channel]))
        want_norm[channel] = apply(want_norm[channel])
        got_norm[channel] = apply(got_norm[channel])
        if before != (canonical(want_norm[channel]), canonical(got_norm[channel])):
            applied.add(entry["id"])
    return want_norm, got_norm, applied


def build_report(
    want: dict[str, dict[str, Any]],
    got: dict[str, dict[str, Any]],
    differences: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Compare both sides case by case and answer the report."""
    cases: list[dict[str, Any]] = []
    differing: list[str] = []
    used: dict[str, int] = {entry["id"]: 0 for entry in differences}
    for name in sorted(set(want) | set(got)):
        if name not in want or name not in got:
            differing.append(name)
            cases.append({"name": name, "identical": False, "differing": ["missing"], "digests": {}})
            continue
        want_norm, got_norm, applied = _normalize(want[name], got[name], differences)
        for identifier in applied:
            used[identifier] += 1
        channels = {}
        differs: list[str] = []
        for channel in CHANNELS:
            left = canonical(want_norm.get(channel))
            right = canonical(got_norm.get(channel))
            channels[channel] = digest(want_norm.get(channel))
            if left != right:
                differs.append(channel)
        if differs:
            differing.append(name)
        cases.append(
            {"name": name, "identical": not differs, "differing": differs, "digests": channels},
        )
    stale = sorted(identifier for identifier, count in used.items() if count == 0)
    recorded = [
        {
            "id": entry["id"],
            "channel": entry["channel"],
            "reason": entry["reason"],
            "scope": NORMALIZATION_SCOPES[entry["kind"]],
            "cases": used[entry["id"]],
        }
        for entry in differences
    ]
    return {
        "suite": str(SUITE.relative_to(REPOSITORY)).replace(os.sep, "/"),
        "channels": list(CHANNELS),
        "cases": cases,
        "recorded_differences": recorded,
        "summary": {
            "cases": len(cases),
            "identical": len(cases) - len(differing),
            "differing": differing,
            "stale_differences": stale,
        },
    }


def _display(path: Path) -> str:
    """A path as the log names it: repository-relative when it is inside, else itself."""
    try:
        return path.resolve().relative_to(REPOSITORY).as_posix()
    except ValueError:
        return str(path)


def _preview(value: Any) -> str:
    """One channel's value, short enough to sit beside another in a log line."""
    text = repr(value)
    return text if len(text) <= 240 else f"{text[:240]}..."


def _annotate(lines: Sequence[str]) -> None:
    """Emit one ``::error::`` per line under GitHub Actions; nothing locally."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    print(f"::error title=parity::{lines[0]}" if lines else "::error title=parity::parity failed")
    for line in lines[1:]:
        print(f"::error title=parity::{line}")


def _run(rust_path: Path | None) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Both sides' answers: the binding in-process, Rust from a recorded file or from cargo."""
    want = reference()
    if rust_path is not None:
        payload = json.loads(rust_path.read_text(encoding="utf-8"))
        return want, {case["name"]: case for case in payload["cases"]}
    return want, rust()


class UsageError(Exception):
    """A command line the harness refuses; the message names the fix."""


class _Options(NamedTuple):
    """What the command line asked for: the inputs and the outputs."""

    rust: Path | None
    report: Path | None
    profile: Path | None


#: The value-taking flags, and the option each one fills in.
_VALUED_FLAGS = {"--rust": "rust", "--report": "report", "--profile": "profile"}


def _arguments(argv: Sequence[str] | None) -> _Options:
    """Parse the harness command line."""
    args = list(sys.argv[1:] if argv is None else argv)
    chosen: dict[str, Any] = {"rust": None, "report": REPORT, "profile": None}
    while args:
        flag = args.pop(0)
        if flag == "--no-report":
            chosen["report"] = None
            continue
        if flag not in _VALUED_FLAGS:
            raise UsageError(f"unknown argument {flag!r}")
        if not args:
            raise UsageError(f"{flag} needs a value")
        chosen[_VALUED_FLAGS[flag]] = Path(args.pop(0))
    return _Options(**chosen)


def _failed(error: Exception) -> int:
    """Print why the run stopped, and answer the exit code that class of failure deserves."""
    print(f"parity: {error}", file=sys.stderr)
    if isinstance(error, Missing):
        return 127
    if isinstance(error, Failed):
        _annotate(str(error).splitlines())
    return 1


def _write(path: Path, report: dict[str, Any]) -> None:
    """Write a report where it was asked for, creating the directory a first run needs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"parity: report written to {_display(path)}")


def _profile_run(profile_path: Path) -> int:
    """Measure the fast paths over the suite, write the report and answer the exit code."""
    try:
        measurement = profile()
    except (Missing, Failed, OSError, ValueError, KeyError) as error:
        return _failed(error)
    _write(profile_path, measurement)
    binary = measurement["engines"]["rust-binary"]["total_seconds"]
    native = measurement["engines"]["rust-native-in-process"]["total_seconds"]
    print(f"parity-profile: {measurement['cases']} cases, binding {native}s, binary {binary}s")
    return 0


def _differences(want: dict[str, dict[str, Any]], report: dict[str, Any], got: dict[str, dict[str, Any]]) -> list[str]:
    """Print one line per case and answer every disagreement the report did not record."""
    failures: list[str] = []
    for case in report["cases"]:
        agreed = len(CHANNELS) - len(case["differing"])
        print(f"parity: {case['name']}: {agreed}/{len(CHANNELS)} channels identical")
        if case["identical"]:
            continue
        for channel in case["differing"]:
            failures.append(f"{case['name']}: {channel} differs")
            if channel == "missing":
                failures.append(f"{case['name']}: a side did not run this case")
                continue
            failures.append(f"reference {channel}: {_preview(want[case['name']].get(channel))}")
            failures.append(f"rust {channel}: {_preview(got[case['name']].get(channel))}")
    for identifier in report["summary"]["stale_differences"]:
        failures.append(f"recorded difference {identifier} applies to no case: remove it or explain it again")
    return failures


def _differential_run(rust_path: Path | None, report_path: Path | None) -> int:
    """Diff the binding and the binary over the suite, write the report and answer the exit code."""
    try:
        want, got = _run(rust_path)
        recorded = load_differences()
    except (Missing, Failed, OSError, ValueError, KeyError) as error:
        return _failed(error)

    report = build_report(want, got, recorded)
    summary = report["summary"]
    print(f"parity: {summary['cases']} cases through the binding and the binary, {len(CHANNELS)} channels")
    for entry in report["recorded_differences"]:
        print(f"parity: recorded difference {entry['id']} ({entry['channel']}) applies to {entry['cases']} cases")
    failures = _differences(want, report, got)
    if report_path is not None:
        _write(report_path, report)
    print(f"parity: {summary['identical']}/{summary['cases']} identical")
    if not failures:
        return 0
    for line in failures:
        print(f"parity: {line}", file=sys.stderr)
    _annotate(failures)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run the differential suite, print its answer and write the report.

    ``--rust <path>`` diffs against a recorded binary answer instead of
    running cargo; ``--no-report`` skips the report file; ``--profile <path>``
    measures the fast paths instead of diffing, writing a reproducible report
    and returning.
    """
    try:
        options = _arguments(argv)
    except UsageError as error:
        print(f"parity: {error}", file=sys.stderr)
        return 2
    if options.profile is not None:
        return _profile_run(options.profile)
    return _differential_run(options.rust, options.report)


__all__ = [
    "canonical",
    "digest",
    "load_differences",
    "main",
    "reference",
    "rust",
]
