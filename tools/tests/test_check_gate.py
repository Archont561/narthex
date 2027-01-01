"""The check runner: where it reads the list, and that the list is sane."""

from __future__ import annotations

from pathlib import Path

from narthex_repo import check_gate

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "crossgrain.toml"


def test_the_checks_come_from_the_toml() -> None:
    checks = check_gate.checks_from(MANIFEST)
    assert checks[0] == "repo-alint"
    found = set(checks)
    assert {"rust-features", "rust-lock", "rust-lint", "rust-package", "rust-strata", "rust-test", "parity-check"} <= found
    # The audits have one home: security.yml. The gate carries neither.
    assert "security-audit" not in found
    assert "rust-audit" not in found
    assert "conda-audit" not in found


def test_check_is_not_one_of_its_own_checks() -> None:
    assert "check" not in check_gate.checks_from(MANIFEST)


def test_no_check_is_declared_twice() -> None:
    checks = check_gate.checks_from(MANIFEST)
    assert len(checks) == len(set(checks))
