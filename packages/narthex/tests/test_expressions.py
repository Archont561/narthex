"""The Gherkin expression reader accepts example data, not arbitrary Python."""

from __future__ import annotations

import pytest

from tests.expressions import evaluate_expression


def test_it_reads_literals_and_named_types() -> None:
    assert evaluate_expression("list[int]", {}) == list[int]
    assert evaluate_expression("[1, -2, b'x']", {}) == [1, -2, b"x"]


def test_it_rejects_arbitrary_calls_without_running_them() -> None:
    with pytest.raises(ValueError, match="unknown example name"):
        evaluate_expression("__import__('os').system('false')", {})
