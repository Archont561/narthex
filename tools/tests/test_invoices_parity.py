"""The invoice differential harness: what it refuses, and what it lets pass (task-38)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from narthex_repo import invoices_parity

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def step(argv: Sequence[str]) -> dict[str, Any]:
    """One step of a script, as the script file spells it."""
    return {"argv": list(argv)}


def answer(exit_code: str = "0", out: str = "", err: str = "", ledger: str | None = None) -> dict[str, Any]:
    """One app's four channels."""
    return {"exit_code": exit_code, "stdout": out, "stderr": err, "ledger": ledger}


def difference(case: str, channel: str = "stdout") -> dict[str, Any]:
    """One recorded difference, with everything the loader insists on."""
    return {"case": case, "channel": channel, "reason": "a reason", "closes": "TASK-72"}


def script(tmp_path: Path, payload: dict[str, Any]) -> Path:
    """A script file on disk, because the loader reads one."""
    path = tmp_path / "script.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def differences(tmp_path: Path, payload: dict[str, Any]) -> Path:
    """A differences file on disk."""
    path = tmp_path / "known-differences.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_a_channel_naming_its_own_directory_is_compared_below_it(tmp_path: Path) -> None:
    """The two faces run in two directories; the file each names is still compared."""
    left, right = tmp_path / "python", tmp_path / "rust"
    left.mkdir()
    right.mkdir()
    written = invoices_parity._relocated(f"set workers in {left}/invoice.toml\n", left)
    other = invoices_parity._relocated(f"set workers in {right}/invoice.toml\n", right)
    assert written == other == "set workers in <cwd>/invoice.toml\n"
    assert invoices_parity._relocated(None, left) is None


def test_a_matching_step_is_no_reason_to_fail() -> None:
    report = invoices_parity.compare({"ledger#0": {"python": answer("0", "ok\n"), "rust": answer("0", "ok\n")}}, [])
    assert report["summary"]["differing"] == []
    assert report["summary"]["stale_differences"] == []


def test_a_differing_step_is_named_with_both_sides() -> None:
    answers = {"ledger#0": {"python": answer("0", "#1 Ada\n"), "rust": answer("0", "table\n")}}
    report = invoices_parity.compare(answers, [])
    assert report["summary"]["differing"] == ["ledger#0"]
    assert report["cases"][0]["differing"] == ["stdout"]


def test_a_recorded_difference_excuses_the_step_and_is_reported_as_needed() -> None:
    answers = {"ledger#0": {"python": answer("0", "#1 Ada\n"), "rust": answer("0", "table\n")}}
    report = invoices_parity.compare(answers, [difference("ledger#0")])
    assert report["summary"]["differing"] == []
    assert report["summary"]["stale_differences"] == []
    assert report["recorded_differences"][0]["needed"] is True


def test_a_difference_that_stopped_differing_is_stale() -> None:
    answers = {"ledger#0": {"python": answer("0", "same\n"), "rust": answer("0", "same\n")}}
    report = invoices_parity.compare(answers, [difference("ledger#0")])
    assert report["summary"]["stale_differences"] == ["ledger#0:stdout"]


def test_a_difference_for_a_step_the_script_does_not_run_is_unknown() -> None:
    answers = {"ledger#0": {"python": answer(), "rust": answer()}}
    report = invoices_parity.compare(answers, [difference("ledger#9")])
    assert report["summary"]["unknown_cases"] == ["ledger#9:stdout"]
    assert report["summary"]["stale_differences"] == []


def test_an_absent_ledger_is_a_channel_of_its_own() -> None:
    answers = {
        "empty#0": {"python": answer("0", ""), "rust": answer("0", "")},
        "ledger#0": {"python": answer("0", "", ledger="[]\n"), "rust": answer("0", "", ledger="[]\n")},
    }
    report = invoices_parity.compare(answers, [])
    assert report["summary"]["differing"] == []
    assert report["cases"][0]["digests"]["ledger"] == "absent"
    assert report["cases"][1]["digests"]["ledger"] != "absent"


def test_a_step_with_a_channel_the_report_does_not_know_is_refused(tmp_path: Path) -> None:
    path = differences(tmp_path, {"differences": [difference("ledger#0", "timing")]})
    with pytest.raises(invoices_parity.Failed, match="unknown channel"):
        invoices_parity.load_differences(path)


def test_a_difference_missing_its_reason_is_refused(tmp_path: Path) -> None:
    path = differences(tmp_path, {"differences": [{"case": "ledger#0", "channel": "stdout"}]})
    with pytest.raises(invoices_parity.Failed, match="missing"):
        invoices_parity.load_differences(path)


def test_the_real_script_and_differences_load() -> None:
    scenarios = invoices_parity.load_script()
    entries, unexercised = invoices_parity.load_differences()
    assert {scenario["name"] for scenario in scenarios} >= {"ledger", "refusals"}
    # Nothing is left to declare: TASK-74 drew the framework's own table and
    # error tree the way the reference draws them, so every step is compared.
    assert entries == []
    assert all(entry["closes"] for entry in entries)
    # Every surface the app answers to is run now: a dry run writes nothing,
    # so the script exercises it like any other step.
    assert [entry["surface"] for entry in unexercised] == []
    words = {word for scenario in scenarios for step in scenario["steps"] for word in step["argv"]}
    # The dry-run scenario is the point of TASK-72's third criterion: the
    # script runs it now instead of declaring it unexercised.
    assert "--dry-run" in words
    assert "--as_draft" in words or "--as-draft" in words
    # Every recorded difference names a step the script really has.
    names = {invoices_parity.case_id(scenario["name"], index) for scenario in scenarios for index, _ in enumerate(scenario["steps"])}
    assert {entry["case"] for entry in entries} <= names


def test_a_clean_run_says_so_without_a_parenthesis() -> None:
    report = {"summary": {"cases": 46}}
    assert invoices_parity._summary(report, []) == "invoices-parity: 46 case(s) identical"
    assert invoices_parity._summary(report, [difference("ledger#0", "stdout")]) == (
        "invoices-parity: 46 case(s) identical (1 recorded difference(s) still needed)"
    )


def test_the_script_is_what_the_harness_reads(tmp_path: Path) -> None:
    path = script(tmp_path, {"scenarios": [{"name": "only", "steps": [step(["list"])]}]})
    assert invoices_parity.load_script(path)[0]["name"] == "only"
    with pytest.raises(invoices_parity.Failed, match="no scenarios"):
        invoices_parity.load_script(script(tmp_path, {"scenarios": []}))
    with pytest.raises(invoices_parity.Failed, match="without argv"):
        invoices_parity.load_script(script(tmp_path, {"scenarios": [{"name": "only", "steps": [{}]}]}))


def test_a_step_whose_stdin_is_not_text_is_refused(tmp_path: Path) -> None:
    """A step that names what a session reads names text, or the loader stops."""
    path = script(tmp_path, {"scenarios": [{"name": "only", "steps": [{"argv": ["shell"], "stdin": ["list"]}]}]})
    with pytest.raises(invoices_parity.Failed, match="stdin is not text"):
        invoices_parity.load_script(path)


def test_a_step_whose_files_are_not_name_text_pairs_is_refused(tmp_path: Path) -> None:
    """A step that plants files plants text under names, or the loader stops."""
    path = script(
        tmp_path,
        {"scenarios": [{"name": "only", "steps": [{"argv": ["config", "path"], "files": {"invoice.toml": 8}}]}]},
    )
    with pytest.raises(invoices_parity.Failed, match="files are not name/text pairs"):
        invoices_parity.load_script(path)


def test_a_planted_file_lands_below_the_sides_own_directory(tmp_path: Path) -> None:
    """What a step starts from is written inside the side, and nothing walks out of it."""
    room = tmp_path / "rust"
    room.mkdir()
    invoices_parity._plant(room, {"invoice.toml": "workers = 8\n", "nested/prefs.toml": "a = 1\n"})
    assert (room / "invoice.toml").read_text(encoding="utf-8") == "workers = 8\n"
    assert (room / "nested" / "prefs.toml").is_file()
    with pytest.raises(invoices_parity.Failed, match="outside the run's directory"):
        invoices_parity._plant(room, {"../escape.toml": "a = 1\n"})


def test_the_script_runs_the_service_groups_on_both_faces() -> None:
    """TASK-98: the three service groups are steps, not a promise (AC#3)."""
    scenarios = {scenario["name"]: scenario["steps"] for scenario in invoices_parity.load_script()}
    services = scenarios["services"]
    words = [step["argv"] for step in services]
    shells = {argv[-1] for argv in words if argv[:2] == ["shell", "completion"]}
    assert shells == {"bash", "zsh", "fish", "powershell"}
    # `shell` reads piped lines: a session with no terminal is a script.
    assert any(argv == ["shell"] and "stdin" in step for argv, step in zip(words, services, strict=True))
    # `config path` with a file of the step's own and without one: the walk
    # up finds what was planted, and the answer names it.
    paths = [step for step in services if step["argv"] == ["config", "path"]]
    assert len(paths) == 2
    assert any("files" in step for step in paths)
    assert any("files" not in step for step in paths)
    # One stdio exchange, spoken the way a client speaks it: the handshake,
    # its notification, then a call.
    exchange = [step for step in services if step["argv"] == ["agents", "mcp"]]
    assert len(exchange) == 1
    lines = exchange[0]["stdin"].splitlines()
    assert [json.loads(line)["method"] for line in lines] == [
        "initialize",
        "notifications/initialized",
        "tools/call",
    ]
