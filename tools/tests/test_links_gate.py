"""The link check runs what the run can actually check."""

from __future__ import annotations

import subprocess

import pytest

from narthex_repo import links_gate


def test_offline_flag_is_read_the_way_pixi_writes_it() -> None:
    assert links_gate._offline({"PIXI_OFFLINE": "1"})
    assert links_gate._offline({"PIXI_OFFLINE": "true"})
    assert not links_gate._offline({"PIXI_OFFLINE": "0"})
    assert not links_gate._offline({"PIXI_OFFLINE": "false"})
    assert not links_gate._offline({})


@pytest.mark.parametrize(
    "variable, expected",
    [({"PIXI_OFFLINE": "1"}, ["lychee", "--offline", "backlog"]), ({}, ["lychee", "backlog"])],
)
def test_the_check_is_offline_only_when_the_run_is(monkeypatch: pytest.MonkeyPatch, variable: dict[str, str], expected: list[str]) -> None:
    commands: list[list[str]] = []
    monkeypatch.delenv("PIXI_OFFLINE", raising=False)
    for key, value in variable.items():
        monkeypatch.setenv(key, value)

    def record(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(links_gate, "_run", record)

    assert links_gate.main(["backlog"]) == 0
    assert commands == [expected]


def test_the_reason_is_printed_and_the_exit_code_survives(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A skipped URL is stated once; a real failure keeps its code and reaches the annotation channel."""
    monkeypatch.setenv("PIXI_OFFLINE", "1")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    def failing(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 2, "1 Error\n", "")

    monkeypatch.setattr(links_gate, "_run", failing)

    assert links_gate.main(["backlog"]) == 2
    captured = capsys.readouterr()
    assert "external URLs are not verified in this run" in captured.err
    assert "::error title=links::1 Error" in captured.out
