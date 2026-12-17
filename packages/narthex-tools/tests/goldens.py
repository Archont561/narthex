"""Goldens for the scenarios: what each one produced, written down once and compared afterwards.

Every scenario that ends by saying what a command line wrote -- ``the output is``,
``the exit code is``, ``the record is`` -- knows its own answer in its steps. A golden
records the same answer *beside* the scenario, as bytes, so the Rust port can diff
against it without running Python (doc-16: the goldens arbitrate).

**No text is parsed and no step is re-run.** pytest-bdd hands each step function the
arguments the framework built, ``result`` among them; this plugin records the
``Result`` the run produced -- exit code, records, stdout, stderr -- and writes it
when the scenario is over. A step that compares with a substring still produces a
full golden: the golden is what *ran*, not only what was asserted.

**A golden covers the runs it was asked about.** A scenario whose step asserts on a
``Result`` is a golden; one that only checks a declaration or a converter is not. The
opt-in is the ``Result`` itself: ``RESULT_PARAMS`` is how a step is recognized,
with no list of step names to keep in step with the tests.

Write or re-read them with::

    pytest --goldens                 # compare; a moved golden fails with expected vs actual
    pytest --update-goldens          # write them, then read `git diff` before committing

A golden lives beside the scenarios it belongs to, under ``tests/golden/scenarios``,
keyed by the test's node id -- which pytest makes stable and which already carries the
outline row ("``...-greet-error: missing <name>``").
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any

import pytest

GOLDEN_ROOT = Path(__file__).resolve().parents[1] / "tests" / "golden" / "scenarios"

#: The parameters a step uses to speak about what a run produced. A step that takes one
#: of these is a step that asserts on a run, whatever it is called: the tests name their
#: steps ``the_output_is``, ``then_the_error_says``, ``output_is``, and matching names
#: would silently skip a module that spells one its own way.
RESULT_PARAMS = frozenset({"result", "results", "converted", "run", "failure", "record"})


def pytest_addoption(parser: pytest.Parser) -> None:
    """``--goldens`` to turn the comparison on and ``--update-goldens`` to write the goldens."""
    group = parser.getgroup("goldens")
    group.addoption(
        "--goldens",
        action="store_true",
        default=False,
        help="Compare every scenario that asserts its answer against its golden",
    )
    group.addoption(
        "--update-goldens",
        action="store_true",
        default=False,
        help="Write the goldens instead of comparing (implies --goldens)",
    )


def pytest_configure(config: pytest.Config) -> None:
    """``--update-goldens`` alone turns the comparison on; nothing else changes."""
    if config.getoption("--update-goldens", default=False):
        config.option.goldens = True


#: What a directory of a run is replaced by. The replacement is *padded to the same
#: length*, because the error tree wraps a message by how wide it is: a shorter marker
#: would change where the line broke, so the golden would hold a wrap that the real
#: answer never has.
MARK = "<tmp>"

#: What the checkout of the repository itself is replaced by. A provider's file is
#: recorded where the checkout put it, so a golden would pin the machine it was made
#: on -- and move on every other checkout, a CI runner's included.
REPO = "<repo>"

#: The checkout these tests run from: this file sits at ``packages/<package>/tests/``.
REPO_ROOT = Path(__file__).resolve().parents[3]

#: The environment variable a run reads its width from, and the width a recorded run is laid
#: out for: wider than any message a scenario writes, so no line breaks on a path.
COLUMNS = "COLUMNS"
WIDE = 1000

#: A directory of a run, by shape: the system's temporary directory and what it holds to
#: the end of the path. A path with a space in it would end early; none does, because
#: pytest makes its directories from the test's name.
TEMPORARY = re.compile(re.escape(str(Path(tempfile.gettempdir()))) + r"[^\s\"'\n\\]*")


def portable(text: str, roots: list[Path]) -> str:
    """``text`` with the checkout and every directory of a run replaced by their markers.

    A golden that holds ``/tmp/pytest-269/...`` pins the directory the run happened
    in, so it moves on the next run and could never match another implementation.

    The checkout is the same trap in a longer costume: a provider's file is recorded
    where the checkout put it, so the golden would hold ``/home/someone/narthex/...``
    and answer only to that machine. The root of this file's own checkout is replaced
    before the run's directories, so the golden holds ``<repo>`` and any checkout
    answers alike.

    Two ways of knowing a directory is one of the run's, and both are needed:

    - the roots the test was given, longest first, so a nested directory is not
      partly replaced; and
    - anything that *looks* like a directory of a run -- under the system temporary
      directory -- because which fixtures a test asks for is an accident of how it
      was written. ``sandbox`` wraps ``tmp_path`` and the test never names it, so
      root-replacement alone left three goldens holding the directory of one run.

    The replacement is the same length only in the sense that matters: while a golden
    is recorded the layout is pinned wide (``WIDE``), so no line breaks on the
    path and the marker never has to stand in for a wrap decision.
    """
    text = text.replace(str(REPO_ROOT), REPO)
    for root in sorted(roots, key=lambda item: len(str(item)), reverse=True):
        text = text.replace(str(root), MARK)
    return TEMPORARY.sub(MARK, text)


def _json_default(value: Any) -> str:
    """A record the JSON module cannot write is written as its ``repr``, as the IR does for a default.
    A ``Secret`` is the case that matters: its ``repr`` is the mask, so a golden can
    never hold a secret by being written. The marker keeps a value that *is* the text
    apart from one that merely prints like it.
    """
    return f"<{type(value).__name__}: {value!r}>"


def golden_text(result: Any, roots: list[Path] | None = None) -> str:
    """What one run produced, as the file holds it.
    The three channels are written even when empty, so a change from "nothing" to
    "something" is a diff of one channel rather than a moved boundary. Records are
    JSON, one per line, in the order the command wrote them.
    """
    roots = [] if roots is None else roots
    records = "".join(json.dumps(record, sort_keys=False, ensure_ascii=False, default=_json_default) + "\n" for record in result.records)
    channels = {
        "exit": f"{result.code}\n",
        "stdout": _quote(portable(result.out, roots)),
        "stderr": _quote(portable(result.err, roots)),
        "records": _quote(portable(records, roots)),
    }
    body = "".join(f"## {name}\n{value}\n" for name, value in channels.items() if value)
    return f"# a run: exit code, then the text this run wrote out, to the error stream, and as records\n{body}"


def _quote(text: str) -> str:
    """``text`` with one space put before any line that would read as a channel header."""
    if not text:
        return ""
    lines = text.split(chr(10))
    return chr(10).join(" " + line.strip() if line.startswith(HEADER) else line for line in lines)


#: What a channel header starts with. A body line that starts with it is indented by one space.
HEADER = "## "


#: The channels of a golden, in the order they are written. A line that is one of these
#: starts a channel; nothing inside a channel can be one, because ``_quote`` indents
#: a body line that would read as a header.
CHANNELS = ("exit", "stdout", "stderr", "records")


def parse_golden(text: str) -> dict[str, str]:
    """The *first* run of a golden file, its channels read back exactly.
    The first line is the comment that says what the file is. Each channel starts at a
    line that is the header mark and its name, and runs to the next one. The writer
    separates a channel from the next with one blank line, and puts a space before any
    body line that would itself read as a header; both are undone here, so the round
    trip is lossless.
    A scenario that made two runs writes two blocks; this reads the first. Use
    ``parse_runs`` for all of them.
    """
    runs = parse_runs(text)
    return runs[0] if runs else {}


def parse_runs(text: str) -> list[dict[str, str]]:
    """Every run of a golden file, in the order the scenario made them."""
    runs: list[dict[str, str]] = []
    current: dict[str, list[str]] = {}
    name: str | None = None
    lines = [line for line in text.splitlines() if not line.startswith("# a run:")]
    for line in lines:
        if line.startswith(HEADER) and line[3:] in CHANNELS:
            if line[3:] == CHANNELS[0] and current:
                runs.append(_closed(current))
                current = {}
            name = line[3:]
            current[name] = []
            continue
        if name is not None:
            current[name].append(line[1:] if line.startswith(" ## ") else line)
    if current:
        runs.append(_closed(current))
    return runs


def _closed(channels: dict[str, list[str]]) -> dict[str, str]:
    """One run's channels, each with the blank line before the next header taken off."""
    out: dict[str, str] = {}
    for name, lines in channels.items():
        while lines and lines[-1] == "":
            lines.pop()
        out[name] = "".join(part + chr(10) for part in lines)
    return out


def golden_path(nodeid: str) -> Path:
    """Where the golden of ``nodeid`` lives: one file per test, under a directory per feature group.

    The module is taken relative to the ``tests/`` directory, not to whatever
    rootdir pytest picked. A pytest ``nodeid`` is relative to the rootdir, so in a
    monorepo the same test is ``tests/test_app.py`` when pytest starts inside the
    package and ``packages/narthex/tests/test_app.py`` when it starts at the
    repository root. Anchoring on ``tests/`` makes one golden answer both.
    """
    parts = nodeid.split("::")
    module = parts[0].replace("\\", "/")
    # A nodeid is relative to the rootdir. Strip only the part *before* the
    # `tests/` directory, keeping `tests/` itself, because that is the shape the
    # goldens are stored in: `scenarios/tests/test_app/...`.
    before, sep, after = module.partition("tests/")
    if sep:
        module = f"tests/{after}"
    return_to = module.removesuffix(".py")
    name = "__".join(part.replace("/", "_") for part in parts[1:]) or "root"
    return GOLDEN_ROOT / return_to / f"{name}.txt"


def _roots_of(request: pytest.FixtureRequest) -> list[Path]:
    """The directories this test may name in its output: its ``tmp_path``, and the base it was made under."""
    found: list[Path] = []
    for name in ("tmp_path", "tmp_path_factory"):
        if name in request.fixturenames:
            value = None
            with suppress(pytest.FixtureLookupError):
                value = request.getfixturevalue(name)
            if isinstance(value, Path) and name == "tmp_path":
                # A ``sandbox`` fixture wraps ``tmp_path`` and the test never names it, so the
                # directory it wrote into is not a fixture this test asked for. It is still the
                # root of every path in the output -- and *which* roots are found must not change
                # the answer, because the tree wraps a message by how long the path is.
                base = getattr(value, "parent", None)
                if isinstance(base, Path):
                    found.append(base)
            if isinstance(value, Path):
                found.append(value)
            else:
                base = getattr(value, "base_dir", None)
                if isinstance(base, Path):
                    found.append(base)
    return found


class GoldenRecorder:
    """The runs one scenario made, in order, and where its golden would be."""

    def __init__(self, nodeid: str) -> None:
        self.nodeid = nodeid
        self.runs: list[str] = []


def pytest_bdd_after_step(
    request: pytest.FixtureRequest,
    step: Any,
    step_func: Any,
    step_func_args: dict[str, Any],
) -> None:
    """Record the run a golden step speaks about, once per scenario."""
    recorder: GoldenRecorder | None = getattr(request.node, "_golden", None)
    if recorder is None or not RESULT_PARAMS.intersection(step_func_args):
        return
    result = step_func_args.get("result")
    if result is None or not hasattr(result, "records"):
        return
    text = golden_text(result, _roots_of(request))
    if text not in recorder.runs:
        recorder.runs.append(text)


#: The tag that says a scenario's answer holds facts of the machine rather than decisions:
#: it is checked by its steps and records no golden. See ``cli/doctor.feature``.
NO_GOLDEN = "environment"


def pytest_bdd_before_scenario(request: pytest.FixtureRequest) -> None:
    """Start recording, if this run compares goldens at all, and stop the layout wrapping on paths.
    A tree wraps a long message by how wide the line can be, and a scenario's output holds
    the directory the run wrote into -- whose length changes with every run of pytest. A
    golden that recorded where that line broke would move whenever the temporary directory
    grew a digit. So the width is pinned while a golden is being recorded: the message is
    what the golden is for, and a wrap chosen by a directory name is not part of the answer.
    ``COLUMNS`` in the process environment is what a run reads unless it was handed an
    ``env`` of its own -- and a test that hands one over has to say so itself. See
    ``tests.support.wide`` for why that is not something this hook can fix.
    """
    if request.config.getoption("--goldens", default=False) and NO_GOLDEN not in request.node.keywords:
        request.node._golden = GoldenRecorder(request.node.nodeid)
        request.node._golden_columns = os.environ.get(COLUMNS)
        os.environ[COLUMNS] = str(WIDE)


@pytest.hookimpl(tryfirst=True)
def pytest_bdd_step_error(request: pytest.FixtureRequest) -> None:
    """A failed step leaves no golden: a golden of a failed run would pin the failure."""
    recorder: GoldenRecorder | None = getattr(request.node, "_golden", None)
    if recorder is not None:
        recorder.runs.clear()
        recorder.nodeid = ""
        request.node._golden = None


def pytest_bdd_after_scenario(request: pytest.FixtureRequest) -> None:
    """Compare (or write) what the scenario produced, and put the width back."""
    before = getattr(request.node, "_golden_columns", None)
    if hasattr(request.node, "_golden_columns"):
        if before is None:
            os.environ.pop(COLUMNS, None)
        else:
            os.environ[COLUMNS] = before
        del request.node._golden_columns
    recorder: GoldenRecorder | None = getattr(request.node, "_golden", None)
    if recorder is None or not recorder.runs:
        return
    wanted = golden_path(recorder.nodeid)
    written = "\n".join(recorder.runs)
    if request.config.getoption("--update-goldens", default=False):
        wanted.parent.mkdir(parents=True, exist_ok=True)
        wanted.write_text(written, encoding="utf-8")
        return
    if not wanted.is_file():
        raise AssertionError(f"no golden at {wanted.relative_to(GOLDEN_ROOT)}; write it with --update-goldens")
    assert wanted.read_text(encoding="utf-8") == written, (
        f"the golden of this scenario moved: {wanted.relative_to(GOLDEN_ROOT)}\n"
        "read the diff; if the new answer is right, run pytest --update-goldens and commit the file"
    )
