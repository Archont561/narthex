"""The distribution build runs against the environment, never against PyPI.

``build_distribution`` passes ``--no-isolation``, so the backend is an input of
the profile rather than something a resolver fetches mid-build. These tests pin
the two halves of that: the flag reaches ``build``, and a missing backend is a
message naming the profile that carries it rather than an ``ImportError`` from
``pyproject_hooks``.

The build itself is exercised end to end by
``packages/narthex/tests/test_packaging.py`` (the sdist contents), where maturin
is present because ``pixi.toml`` names it.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from typing import TYPE_CHECKING, Any

import pytest

from narthex_repo import build_distribution

if TYPE_CHECKING:
    from pathlib import Path


def test_the_build_does_not_isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolation would download a backend no lock in the repository names."""
    calls: list[list[str]] = []

    def recorded(command: list[str], **kwargs: Any) -> None:
        calls.append(command)

    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *args, **kwargs: object())
    monkeypatch.setattr(subprocess, "run", recorded)
    build_distribution.build_distribution("narthex-tools", tmp_path)

    assert len(calls) == 1
    command = calls[0]
    assert command[:4] == [sys.executable, "-m", "build", "--no-isolation"], command
    assert "--sdist" not in command


def test_the_sdist_only_build_keeps_the_flag_and_adds_one(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def recorded(command: list[str], **kwargs: Any) -> None:
        calls.append(command)

    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *args, **kwargs: object())
    monkeypatch.setattr(subprocess, "run", recorded)
    build_distribution.build_distribution("narthex-tools", tmp_path, sdist_only=True)

    command = calls[0]
    assert "--no-isolation" in command
    assert command[command.index("--no-isolation") + 1] == "--sdist"


def test_a_missing_backend_names_the_profile_that_carries_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The failure says what to restore, and never reaches a channel to find out."""
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *args, **kwargs: None)
    with pytest.raises(SystemExit) as caught:
        build_distribution.build_distribution("narthex-tools", tmp_path)
    said = str(caught.value)
    assert "maturin is not in this environment" in said
    assert "isolock fetch --profile dev" in said
    assert "pixi run --locked -e py" in said


def test_the_runtime_staging_keeps_the_two_crates_maturin_needs() -> None:
    """The wheel build stages the private crate beside the manifest that points at it."""
    staged = build_distribution.PACKAGES["narthex"] / "pyproject.toml"
    manifest = staged.read_text(encoding="utf-8")
    assert 'build-backend = "maturin"' in manifest
    assert build_distribution.ROOT / "crates" / "narthex-py" / "Cargo.toml" in build_distribution.ROOT.glob("crates/narthex-py/Cargo.toml")
