"""The cargo gate wrapper: which legs it runs, and what it refuses."""

from __future__ import annotations

import os
import shutil
from unittest import mock

from narthex_repo import rust_gate


def test_every_leg_of_the_workspace_surface_is_declared() -> None:
    assert sorted(rust_gate.ALL_LEGS) == [
        "audit",
        "clippy",
        "coverage",
        "deny",
        "fmt",
        "lock",
        "lock-generate",
        "strata",
        "test",
    ]


def test_clippy_and_test_take_the_committed_lock() -> None:
    assert "--locked" in rust_gate.SIMPLE_LEGS["clippy"]
    assert "--locked" in rust_gate.SIMPLE_LEGS["test"]


def test_coverage_lands_where_the_gitignore_still_covers_it() -> None:
    assert str(rust_gate.COVERAGE_OUTPUT).startswith("coverage/")


def test_an_unknown_leg_is_refused() -> None:
    assert rust_gate.main(["nonesuch"]) == 2


def test_no_leg_at_all_is_refused() -> None:
    assert rust_gate.main([]) == 2


def test_a_missing_cargo_says_so() -> None:
    with mock.patch.dict(os.environ, {"PATH": ""}):
        assert rust_gate.main(["fmt"]) == 127


def test_deny_checks_policy_and_leaves_advisories_to_audit() -> None:
    with (
        mock.patch.object(shutil, "which", return_value="/bin/cargo-deny"),
        mock.patch.object(rust_gate, "_run", return_value=0) as run,
    ):
        assert rust_gate.main(["deny"]) == 0
    run.assert_called_once_with("deny", ["cargo", "deny", "check", "licenses", "bans", "sources"])
