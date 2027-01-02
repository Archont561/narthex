"""The cargo gate wrapper: which legs it runs, and what it refuses."""

from __future__ import annotations

import os
import shutil
import tomllib
from pathlib import Path
from unittest import mock
from unittest.mock import call

from narthex_repo import rust_gate

ROOT = Path(__file__).resolve().parents[2]


def test_every_leg_of_the_workspace_surface_is_declared() -> None:
    assert sorted(rust_gate.ALL_LEGS) == [
        "audit",
        "clippy",
        "coverage",
        "deny",
        "features",
        "fmt",
        "lock",
        "lock-generate",
        "strata",
        "test",
    ]


def test_clippy_and_test_take_the_committed_lock() -> None:
    assert "--locked" in rust_gate.SIMPLE_LEGS["clippy"]
    assert "--locked" in rust_gate.SIMPLE_LEGS["test"]


def test_features_test_every_non_default_mode_with_the_committed_lock() -> None:
    with mock.patch.object(rust_gate, "_run", return_value=0) as run:
        assert rust_gate.main(["features"]) == 0
    assert run.call_args_list == [
        call(
            "features",
            ["cargo", "test", "--locked", "-p", "narthex", *features],
        )
        for features in rust_gate.FEATURE_MATRIX
    ]
    assert rust_gate.FEATURE_MATRIX == (
        ("--no-default-features",),
        ("--no-default-features", "--features", "cli"),
        ("--no-default-features", "--features", "macros"),
        # TASK-94's session: the modes are the crate's feature boundary, so a
        # mode the facade declares is a mode the gate builds.
        ("--no-default-features", "--features", "session"),
    )


def test_coverage_lands_where_the_gitignore_still_covers_it() -> None:
    assert str(rust_gate.COVERAGE_OUTPUT).startswith("coverage/")


def test_pixi_provisions_the_prebuilt_cargo_tools() -> None:
    manifest = tomllib.loads((ROOT / "pixi.toml").read_text(encoding="utf-8"))
    dependencies = manifest["feature"]["py"]["dependencies"]
    assert {"cargo-audit", "cargo-deny", "cargo-llvm-cov"} <= dependencies.keys()
    # The Cargo exception is intentional: there is no conda-forge strata package.
    assert "cargo-strata" not in dependencies


def test_an_unknown_leg_is_refused() -> None:
    assert rust_gate.main(["nonesuch"]) == 2


def test_no_leg_at_all_is_refused() -> None:
    assert rust_gate.main([]) == 2


def test_a_missing_cargo_says_so() -> None:
    with mock.patch.dict(os.environ, {"PATH": ""}):
        assert rust_gate.main(["fmt"]) == 127


def test_coverage_uses_the_environment_binary_without_installing(tmp_path: Path) -> None:
    output = tmp_path / "coverage/rust/lcov.info"
    with (
        mock.patch.object(rust_gate, "COVERAGE_OUTPUT", output),
        mock.patch.object(shutil, "which", return_value=None) as which,
        mock.patch.object(rust_gate, "_run", return_value=0) as run,
    ):
        assert rust_gate.main(["coverage"]) == 0
    run.assert_called_once_with("coverage", ["cargo", "llvm-cov", "--workspace", "--lcov", "--output-path", str(output)])
    which.assert_not_called()


def test_audit_and_deny_use_environment_binaries_without_installing() -> None:
    with (
        mock.patch.object(shutil, "which", return_value=None) as which,
        mock.patch.object(rust_gate, "_run", return_value=0) as run,
    ):
        assert rust_gate.main(["audit"]) == 0
        assert rust_gate.main(["deny"]) == 0
    assert run.call_args_list == [
        call("audit", ["cargo", "audit"]),
        call("deny", ["cargo", "deny", "check", "licenses", "bans", "sources"]),
    ]
    which.assert_not_called()


def test_deny_checks_policy_and_leaves_advisories_to_audit() -> None:
    with mock.patch.object(rust_gate, "_run", return_value=0) as run:
        assert rust_gate.main(["deny"]) == 0
    run.assert_called_once_with("deny", ["cargo", "deny", "check", "licenses", "bans", "sources"])


def test_strata_restores_the_pinned_crate_with_cargo_then_checks() -> None:
    with (
        mock.patch.object(shutil, "which", return_value=None),
        mock.patch.object(rust_gate, "_run", return_value=0) as run,
    ):
        assert rust_gate.main(["strata"]) == 0
    assert run.call_args_list == [
        call("strata", ["cargo", "install", "cargo-strata", "--version", "0.5.2", "--locked"]),
        call("strata", ["cargo", "strata", "check"]),
    ]


def test_strata_uses_an_already_restored_cargo_binary() -> None:
    with (
        mock.patch.object(shutil, "which", return_value="/bin/cargo-strata"),
        mock.patch.object(rust_gate, "_run", return_value=0) as run,
    ):
        assert rust_gate.main(["strata"]) == 0
    run.assert_called_once_with("strata", ["cargo", "strata", "check"])
