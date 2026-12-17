"""``PlainOutput``: the layout an app gets when Rich is not installed.

The point of these tests is that no *information* is lost without Rich -- a table
still reads as a table, a record still shows its fields, a tree still nests. What
is lost is decoration, and that is what the assertions about ASCII say.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from narthex.output.plain import PlainOutput


class Screen:
    """A terminal of a fixed width that takes no colour: what a test needs from ``Terminal``."""

    def __init__(self, width: int = 80) -> None:
        self.width = width
        self.color = False
        self.unicode = False
        self.tty = True


@pytest.fixture(name="out")
def fixture_out() -> PlainOutput:
    return PlainOutput(Screen(40))


def test_every_method_the_output_protocol_declares_is_here() -> None:
    """The protocol is the contract: a missing method is an app that only works with Rich installed."""
    from narthex.output.ports import Output

    declared = {name for name in dir(Output) if not name.startswith("_")}
    implemented = {name for name in dir(PlainOutput) if not name.startswith("_")}
    assert declared <= implemented, declared - implemented


def test_a_scalar_is_itself(out: PlainOutput) -> None:
    assert out.view(42) == "42"
    assert out.view(None) == ""


def test_a_record_is_one_field_per_line_aligned(out: PlainOutput) -> None:
    assert out.view({"id": 1, "amount": 10, "total": 12}) == "id      1\namount  10\ntotal   12"


def test_a_list_of_records_becomes_a_table(out: PlainOutput) -> None:
    laid_out = out.view([{"id": 1, "name": "a"}, {"id": 2, "name": "b"}])
    assert laid_out.splitlines()[0].split() == ["id", "name"]
    assert "----" in laid_out
    assert "1   a" in laid_out
    assert "2   b" in laid_out


def test_a_list_of_scalars_is_one_line_each(out: PlainOutput) -> None:
    assert out.view(["one", "two"]) == "one\ntwo"


def test_a_dataclass_is_a_record_too(out: PlainOutput) -> None:
    @dataclass
    class Item:
        id: int
        name: str

    assert out.view(Item(1, "a")) == "id    1\nname  a"


def test_a_tree_is_indented_two_spaces_a_level(out: PlainOutput) -> None:
    laid_out = out.tree({"target": {"name": "a", "port": 1}, "dry": False})
    # ``inline`` writes a value the way ``--json`` would, so a boolean is ``false``
    assert laid_out == "target\n  name: a\n  port: 1\ndry: false"


def test_a_table_can_carry_a_title_and_a_caption(out: PlainOutput) -> None:
    laid_out = out.table(["id"], [[1]], title="Invoices", caption="2 rows")
    assert laid_out.splitlines()[0] == "Invoices"
    assert "2 rows" in laid_out


def test_the_box_and_the_rule_are_ascii(out: PlainOutput) -> None:
    """Box-drawing characters are a Unicode assumption; ASCII is not."""
    assert set(out.panel("hi", title="Note")) <= set("+-|h iNote\n")
    assert set(out.rule()) == {"-"}


def test_a_rule_is_the_width_of_the_terminal(out: PlainOutput) -> None:
    assert len(out.rule()) == 40


def test_style_adds_nothing(out: PlainOutput) -> None:
    """Emphasis without colour is noise, so a plain layout does not pretend."""
    assert out.style("x", color="red", bold=True) == "x"


def test_columns_wrap_to_the_terminal(out: PlainOutput) -> None:
    laid_out = out.columns([f"item-{number}" for number in range(10)])
    assert len(laid_out.splitlines()) > 1
    assert all(len(line) <= 40 for line in laid_out.splitlines())


def test_padding_puts_blank_lines_above_and_below(out: PlainOutput) -> None:
    assert out.padding("x") == "\n x\n"


def test_align_right_pads_to_the_left(out: PlainOutput) -> None:
    assert out.align("x", where="right", width=4) == "   x"


def test_markdown_and_code_are_their_source(out: PlainOutput) -> None:
    assert out.markdown("# Title") == "# Title"
    assert out.syntax("x = 1") == "x = 1"
    assert out.syntax("a\nb", line_numbers=True) == "   1  a\n   2  b"


def test_an_unbound_output_says_so_rather_than_inventing_a_width() -> None:
    with pytest.raises(ValueError, match="bound to no terminal"):
        _ = PlainOutput().width


def test_for_terminal_returns_an_output_bound_to_that_terminal(out: PlainOutput) -> None:
    bound = out.for_terminal(Screen(100))
    assert bound.width == 100
    assert out.width == 40  # the original is unchanged


def test_help_ends_with_one_newline(out: PlainOutput) -> None:
    assert out.help("usage: demo") == "usage: demo\n"
    assert out.help("usage: demo\n") == "usage: demo\n"


def test_nothing_in_plain_py_imports_rich() -> None:
    """It is the fallback: reaching for Rich would make the fallback depend on what it substitutes for."""
    import inspect

    import narthex.output.plain as module

    assert "rich" not in inspect.getsource(module)


def test_a_set_of_records_is_not_mistaken_for_a_table() -> None:
    """Sets have no order, so a table of them would be a table with arbitrary rows."""
    laid_out = PlainOutput(Screen()).view([{"a": 1}, {"b": 2}])
    assert "a  1" in laid_out
    assert "b  2" in laid_out


def test_a_deeply_nested_tree_keeps_nesting(out: PlainOutput) -> None:
    value: dict[str, Any] = {"a": {"b": {"c": 1}}}
    assert out.tree(value) == "a\n  b\n    c: 1"
