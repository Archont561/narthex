"""Diff the two implementations over the reference suite (task-37).

The point of moving the engine to Rust is that it behaves exactly like the
Python reference, and that is demonstrated rather than assumed: every case in
``crates/narthex-core/tests/fixtures/pipeline/cases.json`` is run through
Python's ``engine.drive`` *now* -- not read from the fixture's recorded copy --
and through the Rust facade's own ``run_with`` in
``examples/conformance/src/bin/parity.rs``; the harness then diffs the four
channels the acceptance criteria name -- the exit code, the records, the two
streams -- plus the trace of what crossed and the document the declarations
assemble.

What is not compared is recorded: ``conformance/known-differences.json``
carries one entry per normalization the harness applies, each with its
reason, and the harness fails on an entry no case needed -- a difference that
stopped existing is recorded as gone, not kept as folklore. A channel that
differs for a case no entry covers fails the run with both values printed.

The report is deterministic: no timestamps, no durations, no absolute paths,
one digest per channel per case, so ``crossgrain run parity-check`` answers
with the same bytes on every machine -- which is what makes it reproducible
in CI rather than merely run there.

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
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import ModuleType

#: The repository root: the suite, the differences file and the report are
#: all named against it.
REPOSITORY = Path(__file__).resolve().parents[3]

#: The suite both implementations are run over.
SUITE = REPOSITORY / "crates" / "narthex-core" / "tests" / "fixtures" / "pipeline" / "cases.json"

#: The reference implementation's own fixture module: the apps behind the
#: documents, and the entry that runs them.
REFERENCE_MODULE = SUITE.parent.parent / "pipeline_fixtures.py"

#: Where the recorded differences live, each with its reason.
DIFFERENCES = REPOSITORY / "conformance" / "known-differences.json"

#: Where the report lands by default -- under ``target/``, which .gitignore
#: already carries: a report is an answer about a tree, not a source file.
REPORT = REPOSITORY / "target" / "parity" / "report.json"

#: The root example crate and binary that answer for the Rust implementation.
EXAMPLE_CRATE = "conformance"
EXAMPLE = "parity"

#: The engines the differential's in-process reference side can be driven
#: with, selected by ``NARTHEX_ENGINE`` (task-40). A transition mechanism for
#: this harness -- the one place both engines legitimately coexist during the
#: cutover -- not a production fallback. The default is ``"python"``: the
#: differential's job is to judge the implementation against the pure-Python
#: oracle, and that oracle is the reference side.
ENGINES = ("python", "rust")

#: The environment variable that names the engine the harness drives.
ENGINE_FLAG = "NARTHEX_ENGINE"


def select_engine(environ: Mapping[str, str]) -> str:
    """Which engine the differential's in-process reference side drives.

    Reads ``NARTHEX_ENGINE``: ``"python"`` drives the pure-Python oracle
    through ``engine.drive``; ``"rust"`` drives the native engine in-process
    through ``run_native``. The default is ``"python"`` so the differential
    judges the implementation against the oracle.

    An unset or unrecognized value is a clear error, never a silent fallback:
    the native-only stance (TASK-80) rules out a hidden Python fallback, and
    this selector is a transition mechanism, not one. ``Mapping`` is
    structural -- ``os.environ`` itself answers this question.
    """
    name = (environ.get(ENGINE_FLAG, ENGINES[0]) or "").strip().lower()
    if name not in ENGINES:
        raise ValueError(
            f"{ENGINE_FLAG} must be one of {ENGINES}, not {name!r}; "
            "it is a transition selector for the differential harness, "
            "not a production fallback (task-40, TASK-80)"
        )
    return name


#: What both sides are asked to agree on, in the order the report lists them.
CHANNELS = ("exit_code", "records", "stdout", "stderr", "trace", "document")

#: Provenance is normalized only on declaration objects at their IR paths.
#: In particular, these names are ordinary user-data keys inside `$defs` and
#: payload mappings; they are not globally interchangeable with provenance.
DECLARATION_LOCATIONS: dict[str, frozenset[str]] = {
    "command": frozenset({"file", "line", "source"}),
    "dependency": frozenset({"file", "line"}),
    "hook": frozenset({"file", "line", "source"}),
    "renderer": frozenset({"file", "line", "source"}),
    "problem": frozenset({"file", "line"}),
}


class Missing(Exception):
    """A tool the harness needs is not on this machine."""


class Failed(Exception):
    """One side could not be run, or answered with something the harness cannot read."""


def _reference_module() -> ModuleType:
    """The fixture module, loaded from the path it lives at under the crate."""
    spec = importlib.util.spec_from_file_location("pipeline_fixtures", REFERENCE_MODULE)
    if spec is None or spec.loader is None:
        raise Failed(f"the reference module at {REFERENCE_MODULE} cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    # Registered before exec so the functions it defines are named
    # `pipeline_fixtures` in the IR -- the key both sides script a crossing by.
    sys.modules["pipeline_fixtures"] = module
    spec.loader.exec_module(module)
    return module


def _python_reference() -> dict[str, dict[str, Any]]:
    """Run every case through the pure-Python oracle and answer what it produced.

    ``Case.run`` drives ``engine.drive`` on the app the document came from, so
    the answers are Python's behavior at this commit rather than the copy
    recorded when the fixtures were written.
    """
    artifacts: dict[str, dict[str, Any]] = {}
    for case in _reference_module().cases():
        ran = case.run()
        name = ran["name"]
        artifacts[name] = {"name": name, "document": ran["document"], **ran["expected"]}
    return artifacts


def _native_reference() -> dict[str, dict[str, Any]]:
    """Run every case through the native engine in-process and answer what it produced.

    Mirrors ``Case.run`` but swaps the pure-Python ``drive`` for the native
    ``drive`` (the public ``run_native`` path), so the differential can
    validate the native engine against the Rust binary rather than against the
    Python oracle. The host and the trace are the fixture's own: the same
    scripted host answers prompts, and the same Python bodies that cross back
    append to the same trace, so the channels are comparable.
    """
    import asyncio

    from narthex.runtime.native import drive as native_drive

    fixture = _reference_module()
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


def reference(engine: str = ENGINES[0]) -> dict[str, dict[str, Any]]:
    """Run every case through the reference engine named by ``engine``.

    ``"python"`` drives the pure-Python oracle through ``engine.drive``;
    ``"rust"`` drives the native engine in-process through ``run_native``.
    The default is the oracle: the differential judges the implementation
    against Python's behavior at this commit.
    """
    if engine == "rust":
        return _native_reference()
    return _python_reference()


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


# ---------------------------------------------------------------- profile


def _profile_cases(engine: str) -> tuple[dict[str, dict[str, Any]], dict[str, float], float]:
    """Run every case through ``engine``, timing each; answer artifacts, per-case, total.

    The two in-process engines are timed case by case so the report can name
    where the time goes; the binary side is a single ``cargo run`` and is timed
    as a whole. Durations are machine-dependent; the structure and the case set
    are what make the report reproducible.
    """
    import asyncio
    import time

    fixture = _reference_module()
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
    the native engine in-process (the fast path Python consumers use), and the
    Rust binary (``cargo run``). The first call to each engine warms the import
    and the build, so what is measured is the steady state rather than first-run
    cost. The report is deterministic in structure -- same keys, sorted, no
    timestamps, no absolute paths -- though the durations themselves are
    machine-dependent, which is what a performance measurement is.
    """
    import time

    # Warm up: first-run import and cargo build are not what the report measures.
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


def _strip_declaration(value: Any, kind: str) -> Any:
    """Remove provenance from one declaration, and from its declaration children."""
    if not isinstance(value, dict):
        return value
    result = {key: item for key, item in value.items() if key not in DECLARATION_LOCATIONS[kind]}
    if kind == "command":
        for key, child_kind in (("depends", "dependency"), ("problems", "problem")):
            children = value.get(key)
            if isinstance(children, list):
                result[key] = [_strip_declaration(child, child_kind) for child in children]
    return result


def _strip_mount(value: Any) -> Any:
    """Normalize the descriptor carried by a command mount wrapper."""
    if not isinstance(value, dict):
        return value
    result = dict(value)
    if isinstance(value.get("command"), dict):
        result["command"] = _strip_declaration(value["command"], "command")
    return result


def _strip_node(value: Any) -> Any:
    """Walk only the structural children of an IR node."""
    if not isinstance(value, dict):
        return value
    result = dict(value)
    for key, kind in (("hooks", "hook"), ("renderers", "renderer"), ("problems", "problem")):
        children = value.get(key)
        if isinstance(children, list):
            result[key] = [_strip_declaration(child, kind) for child in children]
    if isinstance(value.get("command"), dict):
        result["command"] = _strip_declaration(value["command"], "command")
    commands = value.get("commands")
    if isinstance(commands, list):
        result["commands"] = [_strip_mount(child) for child in commands]
    apps = value.get("apps")
    if isinstance(apps, list):
        result["apps"] = [_strip_node(child) for child in apps]
    return result


def strip_locations(value: Any) -> Any:
    """Remove declaration provenance without touching schema or payload data.

    The IR has location fields on command, dependency, hook, renderer, and
    problem declarations. Walking those structural paths is deliberate: a
    recursive key filter would also delete `$defs.properties` entries and
    mappings such as an input default named `line` or `source`.
    """
    return _strip_node(value)


#: Every normalization a recorded difference may name. The registry is the
#: reason a difference file cannot quietly do nothing: a kind that is not
#: here is refused, and a kind that answers nothing is reported as stale.
NORMALIZATIONS: dict[str, Callable[[Any], Any]] = {"strip-locations": strip_locations}

#: The exact scope carried into every report entry for a normalization.
NORMALIZATION_SCOPES: dict[str, str] = {
    "strip-locations": (
        "Declaration provenance only: file/line/source on command, hook, and renderer "
        "declarations, and file/line on dependency and problem declarations. "
        "$defs, input defaults/choices, and payload mappings are preserved."
    )
}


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


def _run(
    rust_path: Path | None,
    engine: str = ENGINES[0],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Both sides' answers: the reference engine named by ``engine``, Rust from a file or from cargo."""
    want = reference(engine)
    if rust_path is not None:
        payload = json.loads(rust_path.read_text(encoding="utf-8"))
        return want, {case["name"]: case for case in payload["cases"]}
    return want, rust()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the differential suite, print its answer and write the report.

    ``--engine python|rust`` selects the engine the in-process reference side
    drives (the ``NARTHEX_ENGINE`` environment variable does the same, and the
    flag overrides it). ``--profile <path>`` measures the fast paths instead of
    diffing, writing a reproducible report and returning.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    rust_path: Path | None = None
    report_path: Path | None = REPORT
    profile_path: Path | None = None
    engine: str | None = None
    while args:
        flag = args.pop(0)
        if flag == "--rust":
            if not args:
                print("parity: --rust needs a path", file=sys.stderr)
                return 2
            rust_path = Path(args.pop(0))
        elif flag == "--report":
            if not args:
                print("parity: --report needs a path", file=sys.stderr)
                return 2
            report_path = Path(args.pop(0))
        elif flag == "--no-report":
            report_path = None
        elif flag == "--engine":
            if not args:
                print("parity: --engine needs python|rust", file=sys.stderr)
                return 2
            engine = args.pop(0)
        elif flag == "--profile":
            if not args:
                print("parity: --profile needs a path", file=sys.stderr)
                return 2
            profile_path = Path(args.pop(0))
        else:
            print(f"parity: unknown argument {flag!r}", file=sys.stderr)
            return 2

    environ: Mapping[str, str] = os.environ
    if engine is not None:
        environ = {**os.environ, ENGINE_FLAG: engine}
    try:
        selected = select_engine(environ)
    except ValueError as error:
        print(f"parity: {error}", file=sys.stderr)
        return 2

    if profile_path is not None:
        try:
            report = profile()
        except Missing as error:
            print(f"parity: {error}", file=sys.stderr)
            return 127
        except Failed as error:
            print(f"parity: {error}", file=sys.stderr)
            _annotate(str(error).splitlines())
            return 1
        except (OSError, ValueError, KeyError) as error:
            print(f"parity: {error}", file=sys.stderr)
            return 1
        profile_path.parent.mkdir(parents=True, exist_ok=True)
        profile_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        speedup = report["speedup"]["native_vs_python"]
        print(f"parity-profile: {report['cases']} cases, native_vs_python speedup {speedup}x")
        print(f"parity: report written to {_display(profile_path)}")
        return 0

    try:
        want, got = _run(rust_path, selected)
        differences = load_differences()
    except Missing as error:
        print(f"parity: {error}", file=sys.stderr)
        return 127
    except Failed as error:
        print(f"parity: {error}", file=sys.stderr)
        _annotate(str(error).splitlines())
        return 1
    except (OSError, ValueError, KeyError) as error:
        print(f"parity: {error}", file=sys.stderr)
        return 1

    report = build_report(want, got, differences)
    summary = report["summary"]
    print(f"parity: {summary['cases']} cases through both implementations, {len(CHANNELS)} channels")
    for entry in report["recorded_differences"]:
        print(f"parity: recorded difference {entry['id']} ({entry['channel']}) applies to {entry['cases']} cases")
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
    for identifier in summary["stale_differences"]:
        failures.append(f"recorded difference {identifier} applies to no case: remove it or explain it again")
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"parity: report written to {_display(report_path)}")

    print(f"parity: {summary['identical']}/{summary['cases']} identical")
    if failures:
        for line in failures:
            print(f"parity: {line}", file=sys.stderr)
        _annotate(failures)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
