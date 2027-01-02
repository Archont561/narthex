"""Diff the two invoice apps over one script (task-38).

TASK-35's suite compares the two *engines* over declarations; this compares the
two *apps* over commands. ``examples/invoice-py`` is the reference and
``examples/invoice-rs`` is the same ledger written with the Rust authoring API,
so every step of ``conformance/invoices/script.json`` is run through both -- each
in directories of its own -- and the four channels a command owns are compared:
the exit code, the two streams, and the ledger file the run left behind.

A step may also say what the run starts from: ``files`` are written inside the
side's own directory before it (a config file the walk up is meant to find), and
``stdin`` is what a session or a server reads, with a closed input for a step
that names none. That is what lets the service groups be steps rather than a
claim: a completion script, a piped session, a config file present or absent,
and an MCP exchange over stdio (TASK-98).

What the Rust facade cannot express yet is not skipped quietly.
``conformance/invoices/known-differences.json`` names one step and channel per
entry with its reason and the task that closes it, and the harness fails on an
entry that has stopped differing: a difference is a debt with a name, never
folklore. The same file's ``unexercised`` list names the surfaces the script
must not run at all -- none today, because both apps declare their writes and a
dry run no longer writes -- and the harness fails if a step starts using one of
them.

The report is deterministic -- case ids, digests and reasons, no timestamps, no
absolute paths, no durations -- so ``crossgrain run invoices-parity`` answers
with the same bytes on every machine, and a change in the bytes is a change in
behaviour.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The repository root: the script, the differences file and the report are all
#: named against it.
REPOSITORY = Path(__file__).resolve().parents[3]

#: The script both apps are run through.
SCRIPT = REPOSITORY / "conformance" / "invoices" / "script.json"

#: Where the recorded differences live, each with its reason.
DIFFERENCES = REPOSITORY / "conformance" / "invoices" / "known-differences.json"

#: The reference app: the package directory and the module `-m` runs.
PYTHON_APP = REPOSITORY / "examples" / "invoice-py"
PYTHON_MODULE = "invoice"

#: The Rust app: the crate, and the binary Cargo puts in the workspace target.
RUST_CRATE = "invoice-rs"
RUST_BINARY = REPOSITORY / "target" / "debug" / f"invoice{'.exe' if os.name == 'nt' else ''}"

#: Where the report lands by default -- under ``target/``, which .gitignore
#: already carries: a report is an answer about a tree, not a source file.
REPORT = REPOSITORY / "target" / "invoices" / "report.json"

#: What both apps are asked to agree on, in the order the report lists them.
CHANNELS = ("exit_code", "stdout", "stderr", "ledger")

#: The ledger each run writes, compared as one more channel.
LEDGER = "invoices.json"

#: What each side's own directory reads as in a channel, so that a command
#: naming the file it writes is compared below the directory, not above it.
SIDE = "<cwd>"

#: What the environment carries into both runs, and nothing else: an
#: `INVOICE_TOKEN` left in a developer's shell must not reach a scenario that
#: never asked for one.
CARRIED = ("PATH", "HOME", "TMPDIR", "SYSTEMROOT", "LANG")


class Missing(Exception):
    """A tool the harness needs is not on this machine."""


class Failed(Exception):
    """The script or the differences file cannot be read, or an app cannot be run."""


def load_script(path: Path = SCRIPT) -> list[dict[str, Any]]:
    """The scenarios, each with its steps, as the script file spells them."""
    data = json.loads(path.read_text(encoding="utf-8"))
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise Failed(f"{path}: no scenarios")
    for scenario in scenarios:
        steps = scenario.get("steps")
        if not scenario.get("name") or not isinstance(steps, list) or not steps:
            raise Failed(f"{path}: a scenario needs a name and at least one step")
        for step in steps:
            if not isinstance(step.get("argv"), list) or not step["argv"]:
                raise Failed(f"{path}: {scenario['name']} has a step without argv")
            if "stdin" in step and not isinstance(step["stdin"], str):
                raise Failed(f"{path}: {scenario['name']} has a step whose stdin is not text")
            files = step.get("files")
            if files is not None and (
                not isinstance(files, dict) or not all(isinstance(name, str) and isinstance(body, str) for name, body in files.items())
            ):
                raise Failed(f"{path}: {scenario['name']} has a step whose files are not name/text pairs")
    return scenarios


def load_differences(path: Path = DIFFERENCES) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The recorded differences and the surfaces the script must not run."""
    data = json.loads(path.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = list(data.get("differences", []))
    for entry in entries:
        missing = sorted({"case", "channel", "reason", "closes"} - entry.keys())
        if missing:
            raise Failed(f"{path}: a difference is missing {', '.join(missing)}")
        if entry["channel"] not in CHANNELS:
            raise Failed(f"{path}: {entry['case']} names an unknown channel {entry['channel']!r}")
    unexercised: list[dict[str, Any]] = list(data.get("unexercised", []))
    for entry in unexercised:
        missing = sorted({"surface", "reason", "closes"} - entry.keys())
        if missing:
            raise Failed(f"{path}: an unexercised surface is missing {', '.join(missing)}")
    return entries, unexercised


def case_id(scenario: str, index: int) -> str:
    """One step's name in the report, and the key a difference names."""
    return f"{scenario}#{index}"


def digest(text: str | None) -> str:
    """One channel's fingerprint, or a marker for a channel with no value."""
    if text is None:
        return "absent"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compare(
    answers: dict[str, dict[str, dict[str, str | None]]],
    differences: Sequence[dict[str, Any]],
    unexercised: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Compare the two sides step by step and answer the report.

    ``answers`` maps a case id to ``python`` and ``rust``, each a mapping of channel
    to the value both sides must agree on. A difference listed for a case and
    channel excuses a mismatch there -- and is reported stale when the two sides
    agree anyway, which is how an entry expires.
    """
    declared = {(entry["case"], entry["channel"]) for entry in differences}
    used: set[tuple[str, str]] = set()
    cases: list[dict[str, Any]] = []
    differing: list[str] = []
    for name in sorted(answers):
        want, got = answers[name]["python"], answers[name]["rust"]
        channels: dict[str, str] = {}
        differs: list[str] = []
        for channel in CHANNELS:
            left = want.get(channel)
            right = got.get(channel)
            channels[channel] = digest(left)
            if left == right:
                continue
            if (name, channel) in declared:
                used.add((name, channel))
            else:
                differs.append(channel)
        if differs:
            differing.append(name)
        cases.append({"name": name, "differing": differs, "digests": channels})
    pairs = {(name, channel) for name in answers for channel in CHANNELS}
    unknown = sorted(declared - pairs)
    stale = sorted((declared & pairs) - used)
    return {
        "script": SCRIPT.relative_to(REPOSITORY).as_posix(),
        "channels": list(CHANNELS),
        "cases": cases,
        "recorded_differences": [
            {
                "case": entry["case"],
                "channel": entry["channel"],
                "reason": entry["reason"],
                "closes": entry["closes"],
                "needed": (entry["case"], entry["channel"]) in used,
            }
            for entry in differences
        ],
        "unexercised": [{"surface": entry["surface"], "reason": entry["reason"], "closes": entry["closes"]} for entry in unexercised],
        "summary": {
            "cases": len(cases),
            "differing": differing,
            "stale_differences": [f"{case}:{channel}" for case, channel in stale],
            "unknown_cases": [f"{case}:{channel}" for case, channel in unknown],
        },
    }


def _environment(overrides: dict[str, str], ledger: Path, python_path: str | None = None) -> dict[str, str]:
    """The environment one run sees: what both apps must agree on, nothing more."""
    env = {name: os.environ[name] for name in CARRIED if name in os.environ}
    env["INVOICE_FILE"] = str(ledger)
    if python_path is not None:
        env["PYTHONPATH"] = python_path
    env.update(overrides)
    return env


def _run(
    command: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdin: str | None = None,
) -> tuple[str, str, str]:
    """One command line: its exit code, its stdout and its stderr, all as text.

    ``stdin`` is what a session or a server reads: a step that names none gets a
    closed input, so a command that reads a line sees the end of the script
    rather than a terminal the harness does not have.
    """
    options: dict[str, Any] = {
        "cwd": cwd,
        "env": env,
        "capture_output": True,
        "text": True,
        "check": False,
        "timeout": 300,
        "input": stdin if stdin is not None else "",
    }
    done = subprocess.run(list(command), **options)  # noqa: S603 -- the arguments are the harness's own
    return str(done.returncode), done.stdout, done.stderr


def build() -> None:
    """Build the Rust app once: the script runs the binary, not `cargo run`.

    `cargo run` would put the build's own chatter on the streams the harness
    compares, so the two are separated: build loudly once, run quietly many.
    """
    cargo = shutil.which("cargo")
    if cargo is None:
        raise Missing("cargo is not on PATH: the Rust app cannot be built")
    options: dict[str, Any] = {"cwd": REPOSITORY, "capture_output": True, "text": True, "check": False, "timeout": 1800}
    done = subprocess.run([cargo, "build", "--quiet", "--locked", "-p", RUST_CRATE], **options)  # noqa: S603
    if done.returncode != 0:
        tail = "\n".join(line for line in (done.stderr or "").splitlines() if line.strip())[-2000:]
        raise Failed(f"the Rust app did not build (cargo exited {done.returncode}):\n{tail}")
    if not RUST_BINARY.exists():
        raise Failed(f"the Rust app built but {RUST_BINARY} is not there")


def run_script(scenarios: Sequence[dict[str, Any]]) -> dict[str, dict[str, dict[str, str | None]]]:
    """Run every step through both apps, from scratch for every scenario."""
    python_path = os.pathsep.join([str(REPOSITORY / "packages" / "narthex" / "src"), str(PYTHON_APP)])
    answers: dict[str, dict[str, dict[str, str | None]]] = {}
    for scenario in scenarios:
        with tempfile.TemporaryDirectory(prefix=f"invoices-{scenario['name']}-") as room:
            root = Path(room)
            sides = {"python": root / "python", "rust": root / "rust"}
            for side in sides.values():
                side.mkdir()
            for index, step in enumerate(scenario["steps"]):
                env = {str(key): str(value) for key, value in (step.get("env") or {}).items()}
                answers[case_id(scenario["name"], index)] = {
                    "python": _observe(
                        [sys.executable, "-m", PYTHON_MODULE, *[str(word) for word in step["argv"]]],
                        cwd=sides["python"],
                        env=_environment(env, sides["python"] / LEDGER, python_path),
                        stdin=step.get("stdin"),
                        files=step.get("files"),
                    ),
                    "rust": _observe(
                        [str(RUST_BINARY), *[str(word) for word in step["argv"]]],
                        cwd=sides["rust"],
                        env=_environment(env, sides["rust"] / LEDGER),
                        stdin=step.get("stdin"),
                        files=step.get("files"),
                    ),
                }
    return answers


def _relocated(text: str | None, cwd: Path) -> str | None:
    """One channel with the side's own directory replaced by ``SIDE``.

    The two faces run in two directories of their own, so a command that names
    the file it writes names a different path on each side without differing:
    the directory is masked and everything below it is still compared byte for
    byte. Two sides that name *different* files inside their own directories
    still differ.
    """
    if text is None:
        return None
    for root in {str(cwd), str(cwd.resolve())}:
        text = text.replace(root, SIDE)
    return text


def _plant(cwd: Path, files: dict[str, str]) -> None:
    """Write the files a step says the run starts from, inside the side's own directory.

    A step that needs a config file present says so in the script; the file is
    written before that step and stays for the ones after it, so a scenario can
    ask what an app answers *with* a file and then without one.
    """
    for name, body in files.items():
        target = (cwd / name).resolve()
        if not target.is_relative_to(cwd.resolve()):
            raise Failed(f"a step's file {name!r} points outside the run's directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


def _observe(
    command: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdin: str | None = None,
    files: dict[str, str] | None = None,
) -> dict[str, str | None]:
    """One app's answer: the four channels, the ledger included when written."""
    if files:
        _plant(cwd, files)
    code, out, err = _run(command, cwd=cwd, env=env, stdin=stdin)
    ledger = cwd / LEDGER
    written = ledger.read_text(encoding="utf-8") if ledger.exists() else None
    return {
        "exit_code": code,
        "stdout": _relocated(out, cwd),
        "stderr": _relocated(err, cwd),
        "ledger": _relocated(written, cwd),
    }


def _preview(value: str | None) -> str:
    """One channel's value, short enough to sit beside another in a log line."""
    if value is None:
        return "<absent>"
    text = repr(value)
    return text if len(text) <= 240 else f"{text[:240]}..."


def _annotate(lines: Sequence[str]) -> None:
    """Emit one ``::error::`` per line under GitHub Actions; nothing locally."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    print(f"::error title=invoices-parity::{lines[0]}" if lines else "::error title=invoices-parity::failed")
    for line in lines[1:]:
        print(f"::error title=invoices-parity::{line}")


def _failures(report: dict[str, Any], answers: dict[str, dict[str, dict[str, str | None]]]) -> list[str]:
    """Every reason this run is not acceptable, in the order the report lists them."""
    summary = report["summary"]
    lines: list[str] = []
    for case in report["cases"]:
        if not case["differing"]:
            continue
        want, got = answers[case["name"]]["python"], answers[case["name"]]["rust"]
        lines.append(f"{case['name']} differs: {', '.join(case['differing'])}")
        for channel in case["differing"]:
            lines.append(f"{case['name']}/{channel}: python {_preview(want.get(channel))} rust {_preview(got.get(channel))}")
    lines.extend(f"{case} is declared to differ and no longer does: delete the entry" for case in summary["stale_differences"])
    lines.extend(f"{case} names a step or channel the script does not have" for case in summary["unknown_cases"])
    return lines


def _summary(report: dict[str, Any], differences: Sequence[dict[str, Any]]) -> str:
    """The line a passing run prints: every case identical, and what is left to close."""
    cases = report["summary"]["cases"]
    if not differences:
        return f"invoices-parity: {cases} case(s) identical"
    return f"invoices-parity: {cases} case(s) identical ({len(differences)} recorded difference(s) still needed)"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the script through both apps, print its answer and write the report."""
    args = list(sys.argv[1:] if argv is None else argv)
    report_path: Path | None = REPORT
    while args:
        flag = args.pop(0)
        if flag == "--report":
            if not args:
                print("invoices-parity: --report needs a path", file=sys.stderr)
                return 2
            report_path = Path(args.pop(0))
        elif flag == "--no-report":
            report_path = None
        else:
            print(f"invoices-parity: unknown argument {flag!r}", file=sys.stderr)
            return 2

    try:
        scenarios = load_script()
        differences, unexercised = load_differences()
        used = {word for scenario in scenarios for step in scenario["steps"] for word in step["argv"]}
        for entry in unexercised:
            if entry["surface"] in used:
                raise Failed(
                    f"the script runs {entry['surface']}, which known-differences.json declares "
                    "unexercised: fix the app, or delete the entry and let the step be compared",
                )
        build()
        answers = run_script(scenarios)
    except Missing as error:
        print(f"invoices-parity: {error}", file=sys.stderr)
        return 2
    except Failed as error:
        print(f"invoices-parity: {error}", file=sys.stderr)
        return 1

    report = compare(answers, differences, unexercised)
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    failures = _failures(report, answers)
    if failures:
        _annotate(failures)
        print(
            f"invoices-parity: {len(failures)} reason(s) this run is not acceptable",
            file=sys.stderr,
        )
        return 1
    print(_summary(report, differences))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
