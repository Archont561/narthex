"""The scenario goldens: that each one holds what its scenario asserted, and nothing else.

A golden is only worth diffing against if it is the *same answer* the scenario checks,
so this reads the two together. For every scenario that asserts what a command line
wrote, the assertion's text must be in the golden's channels; the file must hold only
the four channels of a run; and no directory of a run may leak into it.

What this cannot check is whether the answer is *right*. That is what reading them is
for (task 29 AC2). This keeps the reading honest afterwards: a golden that stops
saying what its scenario says is a failure here, not a diff nobody looks at.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.goldens import CHANNELS, GOLDEN_ROOT, golden_path, parse_golden, parse_runs

FEATURES = Path(__file__).resolve().parents[1] / "features"

#: The first quoted text of a step, either mark: ``the error says "..."`` or ``the output is '...'``.
QUOTED = re.compile(r"""([\"'])(.*?)\1""")

#: Features whose "output" is not a command line's: the MCP server's log, a codec's text.
NOT_RUNS = frozenset({"mcp.feature"})

#: The Gherkin tag of a scenario whose answer holds facts of the machine. The plugin
#: records no golden for it (``tests/goldens.py``), so neither of the two checks below
#: may ask it for one.
ENVIRONMENT = "@environment"


def _environment_features() -> set[str]:
    """The features that hold an ``@environment`` scenario, by file name."""
    return {
        path.name
        for path in FEATURES.rglob("*.feature")
        if any(line.strip().startswith(ENVIRONMENT) for line in path.read_text(encoding="utf-8").splitlines())
    }


#: A step that says a text is absent: a leak check, which no golden can ever satisfy.
NEGATIVE = re.compile(r"does not hold|does not say|never holds|is not in")

#: A step that says what a command wrote: it names a channel and a relation to a text.
CLAIM = re.compile(r"the (?:output|error) (?:is|says|holds)\b|the (?:records?|exit code) is\b|the (?:output|error) is empty")


def _flat(text: str) -> str:
    """``text`` with its whitespace collapsed: how the ``says`` step compares, and how a wrapped line is read."""
    return " ".join(text.split())


def _claims_text(text: str) -> list[str]:
    """The quoted texts of the steps that say what a command wrote, from one feature's text.

    A tag may stand on a `Feature:` line, where it belongs to every scenario in the
    file, or above one `Scenario:`, where it belongs to that one. Both forms are read:
    the file-level tag is inherited, the scenario-level tag is consumed by the scenario
    it precedes.
    """
    found: list[str] = []
    feature_environment = False
    pending = False
    in_environment_scenario = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("@"):
            if ENVIRONMENT in stripped:
                pending = True
            continue
        if stripped.startswith("Feature:"):
            feature_environment, pending = pending, False
            continue
        if stripped.startswith(("Scenario:", "Scenario Outline:", "Rule:")):
            in_environment_scenario = feature_environment or pending
            pending = False
            continue
        if in_environment_scenario:
            continue
        step = stripped
        if not step.startswith(("Then ", "And ", "But ")):
            continue
        if not CLAIM.search(step) or NEGATIVE.search(step):
            continue
        match = QUOTED.search(step)
        found_text = match.group(2) if match else ""
        if found_text and not found_text.startswith("<") and len(found_text) <= 40:
            found.append(found_text)
    return found


def _claims(path: Path) -> list[str]:
    """The quoted texts of the steps of a feature file that say what a command wrote.

    The step has to *name* one of the four channels -- an output, an error, an exit code,
    a record -- and then quote a text. A step that quotes a fragment of a line ("the
    output is three lines" is checked elsewhere) does not count; neither does an
    outline's ``<placeholder>``, whose rows carry the text.

    Nor does a scenario about something else that happens to say "the output": the MCP
    feature says it of the server's log, which is not a command line's stream and has
    no ``Result`` behind it. Those features are named in ``NOT_RUNS``.

    A scenario tagged ``ENVIRONMENT`` is skipped by its tag -- the plugin records no
    golden for it, so asking for one would report a golden as missing that must not exist.
    """
    if path.name in NOT_RUNS:
        return []
    return _claims_text(path.read_text(encoding="utf-8"))


def _slug(title: str) -> str:
    """The test a scenario's title becomes: what pytest-bdd names the generated test.

    Spelling that is punctuation *inside* a word is removed before the split: "the
    caller's loop" becomes ``the_callers_loop`` and "built-in" becomes ``builtin``. A
    slug that kept either as a separator would look for a test that does not exist, and
    report a golden as missing when it is not.
    """
    for mark in ("'", "-", "\u2019"):
        title = re.sub(rf"(?<=\w){mark}(?=\w)", "", title.lower())
    return "test_" + re.sub(r"[^a-z0-9]+", "_", title).strip("_")


def _feature_is_environment(path: Path) -> bool:
    """True when `@environment` stands on the `Feature:` line, where every scenario inherits it."""
    pending = False
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("@"):
            pending = pending or ENVIRONMENT in stripped
            continue
        if stripped.startswith("Feature:"):
            return pending
    return False


def _scenarios(path: Path) -> list[tuple[str, str]]:
    """The scenarios of a feature file that record a golden: each title and its steps.

    A scenario tagged ``ENVIRONMENT`` is left out: its answer is made of facts of
    the machine, and the plugin records none for it, so asking for one would report a
    golden as missing that must never exist.
    """
    found: list[tuple[str, str]] = []
    if _feature_is_environment(path):
        return found
    for chunk in re.split(r"^  (?:Scenario|Scenario Outline): ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
        title, _, body = chunk.partition("\n")
        if ENVIRONMENT in body:
            continue
        found.append((title.strip(), body))
    return found


def _denied_in(step: str) -> list[str]:
    """The texts a step says must not be there: a secret, a value that may not leak."""
    if not step.strip().startswith(("Then ", "And ", "But ")) or not NEGATIVE.search(step):
        return []
    match = QUOTED.search(step)
    return [match.group(2)] if match and match.group(2) else []


class TestAGoldenIsARun:
    """The file says what a run produces, in the four channels a run has, and no more."""

    @pytest.mark.parametrize("path", sorted(GOLDEN_ROOT.rglob("*.txt")), ids=lambda path: path.stem)
    def test_only_the_four_channels_are_written(self, path: Path) -> None:
        """One block per run, each ``exit`` first, then whatever of out, error and records it wrote."""
        text = path.read_text(encoding="utf-8")
        assert text.startswith("# a run:"), "the first line says what the file is"
        order = [line[3:] for line in text.splitlines() if line.startswith("## ")]
        assert order, "no channel was written"
        assert set(order) <= set(CHANNELS), sorted(set(order) - set(CHANNELS))
        assert order[0] == "exit", "a run says what it exited with first"
        ranks = [CHANNELS.index(name) for name in order]
        blocks = [index for index, rank in enumerate(ranks) if rank == 0]
        assert len(blocks) == order.count("exit") == len(blocks)
        for start, end in zip(blocks, [*blocks[1:], len(ranks)], strict=True):
            assert ranks[start:end] == sorted(ranks[start:end]), f"a channel is out of order in {order}"

    @pytest.mark.parametrize("path", sorted(GOLDEN_ROOT.rglob("*.txt")), ids=lambda path: path.stem)
    def test_the_exit_code_is_a_number(self, path: Path) -> None:
        assert parse_golden(path.read_text(encoding="utf-8"))["exit"].strip().isdigit()

    @pytest.mark.parametrize("path", sorted(GOLDEN_ROOT.rglob("*.txt")), ids=lambda path: path.stem)
    def test_a_record_is_one_json_document(self, path: Path) -> None:
        """A record that JSON cannot write is written as its ``repr`` under a marker, which is still JSON."""
        for run in parse_runs(path.read_text(encoding="utf-8")):
            for line in run.get("records", "").splitlines():
                if line.strip():
                    json.loads(line)


class TestAGoldenIsTheAssertion:
    """Each golden holds the answer its scenario asserts -- and no scenario asserts an answer with no golden."""

    def test_every_answer_a_scenario_asserts_is_in_a_golden(self) -> None:
        goldens = {path: path.read_text(encoding="utf-8") for path in GOLDEN_ROOT.rglob("*.txt")}
        assert len(goldens) == 99, "the runtime golden set is the 99 runs asserted by runtime scenarios; recount if it changes"
        missing: list[str] = []
        claimed = 0
        for feature in sorted(FEATURES.rglob("*.feature")):
            for claim in _claims(feature):
                if claim.startswith("<") or "{" in claim:
                    continue  # a placeholder of an outline: its rows are the ones with a text
                claimed += 1
                if not any(_flat(claim) in _flat(text) for text in goldens.values()):
                    missing.append(f"{feature.relative_to(FEATURES)}: {claim[:70]!r}")
        assert claimed == 89, (
            f"the runtime features assert answers in 89 places, and every one has a golden; found {claimed}. "
            "A claim is a step that names one of the four channels and quotes a text of at most 40 "
            "characters, so the number moves when a feature gains or loses such a step -- never "
            "because a run changed. mcp.feature is outside the count by NOT_RUNS. A drop here means "
            "a scenario stopped asserting a channel or a step stopped naming one."
        )
        assert not missing, "a scenario asserts what no golden says:\n" + "\n".join(missing[:10])

    def test_every_scenario_that_asserts_a_run_has_a_golden(self) -> None:
        """The gap between "asserts" and "has a golden" is four scenarios, and each has a reason.

        A scenario is *excluded* when it asserts about something that is not a command
        line's result: the MCP server's log, or the rich renderer called with records
        directly. Everything else has a golden, and the four are named here so that a
        new gap is a failure rather than a quiet absence.
        """
        excluded = {
            ("mcp.feature", "what a command writes for a human goes to the log of the server"),
            ("rich.feature", "a list of records is a table"),
            ("rich.feature", "a record is key and value"),
            ("rich.feature", "a terminal without Unicode gets ASCII boxes"),
        }
        tagged = _environment_features()
        missing = {
            (feature.name, title)
            for feature in sorted(FEATURES.rglob("*.feature"))
            if feature.name not in tagged
            for title, body in _scenarios(feature)
            if any(word in body for word in ("the output", "the error", "the exit code", "the record"))
            and not list(GOLDEN_ROOT.rglob(_slug(title) + "*.txt"))
        }
        assert missing == excluded, sorted(missing ^ excluded)

    def test_a_text_a_scenario_says_is_absent_is_absent_from_its_own_golden(self) -> None:
        """A denial is about the scenario's own run, not about every golden: ``--reveal`` writes the value on purpose.

        The check is scoped to the golden named after the scenario, because that is what
        the step asserts: *this* run did not write this text. A scenario that reveals a
        secret in a second run is exempt, and says so in its steps.
        """
        goldens = {path.stem: path.read_text(encoding="utf-8") for path in GOLDEN_ROOT.rglob("*.txt")}
        denied = 0
        leaked: list[str] = []
        for feature in sorted(FEATURES.rglob("*.feature")):
            for title, body in _scenarios(feature):
                if "--reveal" in body or "revealed" in body:
                    continue  # the scenario is about the value being written
                texts = [text for step in body.splitlines() for text in _denied_in(step)]
                if not texts:
                    continue
                golden = goldens.get(_slug(title))
                if golden is None:
                    continue
                denied += len(texts)
                leaked.extend(f"{feature.name}: {title}: {text!r}" for text in texts if text in golden)
        assert denied >= 4, f"the features deny a text is written, found {denied}"
        assert not leaked, "a golden wrote what its own scenario says it does not:\n" + "\n".join(leaked)

    def test_a_golden_never_holds_a_secret_value(self) -> None:
        """A secret's ``repr`` is the mask, and the golden is written from ``repr``: the mask is all it can hold."""
        for path, text in {path: path.read_text(encoding="utf-8") for path in GOLDEN_ROOT.rglob("*.txt")}.items():
            assert "hunter2" not in text, path
            assert "s3cr3t" not in text, path
        masked = [path for path in GOLDEN_ROOT.rglob("*.txt") if "********" in path.read_text(encoding="utf-8")]
        assert masked, "at least one golden shows that a secret is written as the mask"

    def test_a_golden_never_holds_a_directory_of_a_run(self) -> None:
        for path in GOLDEN_ROOT.rglob("*.txt"):
            text = path.read_text(encoding="utf-8")
            assert "/tmp/" not in text, path  # noqa: S108  # goldens must never capture a machine-local temporary root
            assert "/pytest-" not in text, path

    def test_no_golden_holds_an_absolute_path_of_the_machine(self) -> None:
        """A path a command wrote is portable only after the recorder replaces its run directory."""
        intruders = [
            path
            for path in GOLDEN_ROOT.rglob("*.txt")
            if any(field.startswith("/") for line in path.read_text(encoding="utf-8").splitlines() for field in line.split("\t"))
        ]
        assert not intruders, intruders


def test_the_path_of_a_golden_is_its_node_id() -> None:
    """A golden is named by the test that wrote it, so a reader can go from one to the other."""
    assert golden_path("tests/test_app.py::test_x") == GOLDEN_ROOT / "tests/test_app" / "test_x.txt"
    assert golden_path("tests/test_app.py::test_x[a b-c]") == GOLDEN_ROOT / "tests/test_app" / "test_x[a b-c].txt"
