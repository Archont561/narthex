"""The cargo gate wrapper: which legs it runs, and what it refuses."""

from __future__ import annotations

import os
from unittest import mock

from narthex_repo import rust_gate


def test_the_three_gate_legs_are_declared() -> None:
    assert sorted(rust_gate.LEGS) == ["clippy", "fmt", "test"]


def test_an_unknown_leg_is_refused() -> None:
    assert rust_gate.main(["nonesuch"]) == 2


def test_no_leg_at_all_is_refused() -> None:
    assert rust_gate.main([]) == 2


def test_a_missing_cargo_says_so() -> None:
    with mock.patch.dict(os.environ, {"PATH": ""}):
        assert rust_gate.main(["fmt"]) == 127
