"""Rich, the output of every app: what the console renderer writes.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenarios, then, when

from narthex import App, AppContext, NarthexError
from narthex.output.rich import RichOutput

if TYPE_CHECKING:
    from collections.abc import Sequence

scenarios("output/rich.feature")

ROWS = [{"id": "a-1", "amount": 12.5, "state": "open"}, {"id": "b-2", "amount": 3, "state": "paid"}]
RECORD = {"name": "probe", "tags": ["x", "y"], "nested": {"a": 1, "b": [1, 2]}}


@dataclass(frozen=True)
class Fake:
    """A terminal that is nothing but what an output lays out for."""

    width: int = 80
    color: bool = False
    unicode: bool = True
    tty: bool = True


def rich(**terminal: Any) -> RichOutput:
    """The Rich output of one invocation on a terminal of these settings."""
    return RichOutput().for_terminal(Fake(**terminal))


def run(app: App[Any], *argv: str, tty: bool = True) -> tuple[int, list[Any], str, str]:
    """Run one command line in-process: ``(exit code, records, stdout, stderr)``; a person reads it unless ``tty=False``."""
    out, err = io.StringIO(), io.StringIO()
    code, records = app.invoke(argv, stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=".", interactive=False, tty=tty)
    return code, records, out.getvalue(), err.getvalue()


class TestGolden:
    """What Rich writes at width 80, with colour off: pinned, so a change in the layout is a decision."""

    def test_a_list_of_records_is_a_table(self) -> None:
        assert rich().view(ROWS) == (
            "┌─────┬────────┬───────┐\n"
            "│ id  │ amount │ state │\n"
            "├─────┼────────┼───────┤\n"
            "│ a-1 │   12.5 │ open  │\n"
            "│ b-2 │      3 │ paid  │\n"
            "└─────┴────────┴───────┘"
        )

    def test_a_table_has_its_title_above_it(self) -> None:
        assert rich().table(["id", "amount"], [["a-1", 12.5], ["b-2", 3]], title="Invoices") == (
            "Invoices\n┌─────┬────────┐\n│ id  │ amount │\n├─────┼────────┤\n│ a-1 │   12.5 │\n│ b-2 │      3 │\n└─────┴────────┘"
        )

    def test_a_table_has_a_caption_row_above_its_header(self) -> None:
        assert rich(width=40).table(["item", "qty"], [["x", 1], ["y", 2]], caption="Invoice (a-1: 12)") == (
            "┌───────────────────┐\n"
            "│ Invoice (a-1: 12) │\n"
            "├───────────────────┤\n"
            "│ item     │    qty │\n"
            "├──────────┼────────┤\n"
            "│ x        │      1 │\n"
            "│ y        │      2 │\n"
            "└──────────┴────────┘"
        )

    def test_a_caption_carries_over_the_whole_width_with_its_style(self) -> None:
        assert rich(width=40, unicode=False).table(["item", "qty"], [["x", 1], ["y", 2]], caption="Invoice (a-1: 12)") == (
            "+-------------------+\n"
            "| Invoice (a-1: 12) |\n"
            "|-------------------|\n"
            "| item     |    qty |\n"
            "|----------+--------|\n"
            "| x        |      1 |\n"
            "| y        |      2 |\n"
            "+-------------------+"
        )
        assert rich(width=30, color=True).table(["item"], [["x"]], caption="Invoice") == (
            "┌─────────┐\n"
            "│ \x1b[1mInvoice\x1b[0m │\n"
            "├─────────┤\n"
            "│\x1b[1m \x1b[0m\x1b[1mitem   \x1b[0m\x1b[1m \x1b[0m│\n"
            "├─────────┤\n"
            "│ x       │\n"
            "└─────────┘"
        )

    def test_a_caption_wider_than_the_columns_widens_the_table(self) -> None:
        assert rich(width=80).table(["item", "qty"], [["x", 1]], caption="Invoice (a-1: 12) for customer") == (
            "┌────────────────────────────────┐\n"
            "│ Invoice (a-1: 12) for customer │\n"
            "├────────────────────────────────┤\n"
            "│ item            │          qty │\n"
            "├─────────────────┼──────────────┤\n"
            "│ x               │            1 │\n"
            "└─────────────────┴──────────────┘"
        )

    def test_a_caption_and_a_title_are_two_lines_of_heading(self) -> None:
        drawn = rich(width=20).table(["item"], [["x"]], title="Today", caption="Invoice")
        assert drawn == "Today\n┌─────────┐\n│ Invoice │\n├─────────┤\n│ item    │\n├─────────┤\n│ x       │\n└─────────┘"

    def test_an_empty_caption_is_no_caption(self) -> None:
        assert rich().table(["item"], [["x"]], caption="") == rich().table(["item"], [["x"]])
        assert rich().table([], [], caption="Only a caption") == "┌────────────────┐\n│ Only a caption │\n└────────────────┘"

    def test_a_record_is_key_and_value(self) -> None:
        assert rich().view(RECORD) == "name:   probe\ntags:   x\n        y\nnested: a: 1\n        b: 1\n           2"

    def test_a_nested_value_is_a_tree(self) -> None:
        node = {"name": "probe", "items": ["one", "two"], "deep": {"a": {"b": 1}}}
        assert rich().tree(node) == "name: probe\nitems:\n├── one\n└── two\ndeep:\n└── a:\n    └── b: 1"

    def test_long_text_is_wrapped_to_the_width(self) -> None:
        assert rich(width=24).view({"note": "one two three four five six seven"}) == "note: one two three four\n      five six seven"

    def test_nothing_is_written_for_nothing(self) -> None:
        assert (rich().view(None), rich().view([]), rich().table([], [])) == ("", "", "")

    def test_a_returned_string_is_not_refolded(self) -> None:
        """A string a handler returned is already laid out: Rich may not wrap it.

        This is the difference between a *field* of a record -- which the width
        lays out, and the test above pins doing exactly that -- and the answer
        itself. ``narthex manifest`` returns JSON, and a wrap inside it is a
        newline in a string literal: the file it writes is no longer JSON.
        """
        manifest = json.dumps({"commands": [{"description": "word " * 40}]}, indent=2)
        assert rich().view(manifest) == manifest

    def test_a_wrapped_line_is_not_added_to_a_string_even_at_narrow_widths(self) -> None:
        text = "x" * 200
        assert rich(width=20).view(text) == text


class TestColour:
    """With colour on, the header and the title are bold and the keys of a record are bold."""

    @pytest.fixture(autouse=True)
    def _colour(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A terminal that has colour, and nothing else in the environment for Rich to read."""
        monkeypatch.setattr(os, "environ", {"TERM": "xterm-256color"})

    def test_a_table_with_colour(self) -> None:
        assert rich(color=True).table(["id", "amount"], [["a-1", 12.5]], title="Invoices") == (
            "\x1b[1mInvoices        \x1b[0m\n"
            "┌─────┬────────┐\n"
            "│\x1b[1m \x1b[0m\x1b[1mid \x1b[0m\x1b[1m \x1b[0m│\x1b[1m \x1b[0m\x1b[1mamount\x1b[0m\x1b[1m \x1b[0m│\n"
            "├─────┼────────┤\n"
            "│ a-1 │   12.5 │\n"
            "└─────┴────────┘"
        )

    def test_styled_text(self) -> None:
        output = rich(color=True)
        assert output.style("hi", color="red", bold=True) == "\x1b[1;31mhi\x1b[0m"
        assert output.style("hi", color="bright_cyan", dim=True) == "\x1b[2;96mhi\x1b[0m"
        assert output.style("hi", color="mauve", underline=True) == "\x1b[4mhi\x1b[0m"
        assert rich().style("hi", color="red", bold=True) == "hi"


class TestLiteral:
    """What the data says is data: markup and emoji shortcodes are printed as they are."""

    def test_markup_in_data_is_printed_literally(self) -> None:
        assert rich().view({"note": "[bold]hi[/bold] :smile:"}) == "note: [bold]hi[/bold] :smile:"
        drawn = rich().table(["[b]"], [["[bold]x[/bold]"]])
        assert drawn == "┌────────────────┐\n│ [b]            │\n├────────────────┤\n│ [bold]x[/bold] │\n└────────────────┘"
        assert rich(color=True).style("[bold]hi[/bold]", bold=True) == "\x1b[1m[bold]hi[/bold]\x1b[0m"


class TestAscii:
    """A terminal without Unicode gets ASCII boxes and guides."""

    def test_a_table_is_drawn_in_ascii(self) -> None:
        assert rich(unicode=False).view(ROWS) == (
            "+----------------------+\n"
            "| id  | amount | state |\n"
            "|-----+--------+-------|\n"
            "| a-1 |   12.5 | open  |\n"
            "| b-2 |      3 | paid  |\n"
            "+----------------------+"
        )

    def test_a_tree_is_drawn_in_ascii(self) -> None:
        assert rich(unicode=False).tree({"a": {"b": 1}, "c": [1, 2]}) == "a:\n`-- b: 1\nc:\n+-- 1\n`-- 2"


class TestBlocks:
    """The blocks a renderer function's template can ask for: panels, columns, padding, alignment, Markdown and code."""

    def test_a_panel_is_a_box_with_its_title_on_the_top_edge(self) -> None:
        assert rich(width=20).panel("hi", title="T") == "┌─ T ──────────────┐\n│ hi               │\n└──────────────────┘"
        assert rich(width=10, unicode=False).panel("hi") == "+--------+\n| hi     |\n+--------+"

    def test_nothing_is_written_for_nothing(self) -> None:
        output = rich()
        assert (output.panel(""), output.columns([]), output.padding(""), output.align(""), output.markdown("")) == ("", "", "", "", "")
        assert output.syntax("") == ""

    def test_columns_are_as_many_to_a_line_as_fit(self) -> None:
        assert rich().columns(["a", "b", "c"]) == "a b c"

    def test_padding_is_blank_columns_and_blank_lines(self) -> None:
        assert rich().padding("hi") == "\n hi\n"
        assert rich().padding("hi", size=0) == "hi"

    def test_alignment_is_left_center_or_right(self) -> None:
        assert rich().align("hi", width=10) == "hi"
        assert rich().align("hi", where="center", width=10) == "    hi"
        assert rich().align("hi", where="right", width=10) == "        hi"
        with pytest.raises(NarthexError, match="not left, center or right"):
            rich().align("hi", where="up")

    def test_markdown_is_laid_out(self) -> None:
        assert rich().markdown("# T\n\n- a") == " " * 39 + "T\n\n • a"
        assert rich(unicode=False).markdown("- a\n\n> q") == "\n * a\n\n| q"

    def test_code_is_highlighted_and_its_lexer_must_exist(self) -> None:
        assert rich().syntax("x = 1", lexer="python") == "x = 1"
        assert rich().syntax("x = 1\ny = 2", lexer="python", line_numbers=True) == "  1 x = 1\n  2 y = 2"
        with pytest.raises(NarthexError, match="no lexer named 'nope'"):
            rich().syntax("x", lexer="nope")


class TestPort:
    """The engine asks the output of the app, and only when a human reads the text."""

    def test_an_app_writes_what_its_output_lays_out(self) -> None:
        app: App[Any] = App("probe", output=RichOutput())

        @app.cmd
        def show(ctx: AppContext[Any]) -> str:
            """Show."""
            return ctx.table(["id", "amount"], [["a-1", 12.5]], title="Invoices")

        code, records, out, err = run(app, "show")
        assert (code, err) == (0, "")
        # An in-memory stdout has no encoding, so the host takes it for a terminal without Unicode.
        expected = rich(unicode=False).table(["id", "amount"], [["a-1", 12.5]], title="Invoices")
        assert out == expected + "\n"
        assert records == [expected]

    def test_the_context_asks_the_output_for_tables_trees_and_styles(self) -> None:
        asked: list[str] = []

        class Spy:
            def for_terminal(self, terminal: Any) -> Spy:
                return self

            def view(self, value: Any, *, columns: Sequence[str] | None = None) -> str:
                asked.append("view")
                return "view"

            def table(
                self,
                columns: Sequence[str],
                rows: Sequence[Sequence[Any]],
                *,
                title: str | None = None,
                caption: str | None = None,
            ) -> str:
                asked.append("table")
                return "table"

            def tree(self, value: Any) -> str:
                asked.append("tree")
                return "tree"

            def help(self, text: str) -> str:
                asked.append("help")
                return "help"

            def rule(self, title: str = "") -> str:
                asked.append("rule")
                return "rule"

            def style(self, text: str, **styles: Any) -> str:
                asked.append("style")
                return "style"

            def panel(self, text: str, *, title: str | None = None) -> str:
                asked.append("panel")
                return "panel"

            def columns(self, items: Sequence[str]) -> str:
                asked.append("columns")
                return "columns"

            def padding(self, text: str, *, size: int = 1) -> str:
                asked.append("padding")
                return "padding"

            def align(self, text: str, *, where: str = "left", width: int | None = None) -> str:
                asked.append("align")
                return "align"

            def markdown(self, text: str) -> str:
                asked.append("markdown")
                return "markdown"

            def syntax(self, code: str, *, lexer: str = "text", line_numbers: bool = False) -> str:
                asked.append("syntax")
                return "syntax"

        app: App[Any] = App("probe", output=Spy())

        @app.cmd
        def show(ctx: AppContext[Any]) -> str:
            """Show."""
            return " ".join([ctx.table(["a"], [[1]]), ctx.tree({"a": 1}), ctx.style("x", bold=True), ctx.render({"a": 1})])

        # What the command returns is text, so the engine writes it through the view as well: what the spy answers.
        assert run(app, "show")[2] == "view\n"
        assert asked == ["table", "tree", "style", "view", "view"], asked

    def test_json_output_never_asks_the_output(self) -> None:
        class Refuse:
            def for_terminal(self, terminal: Any) -> Refuse:
                return self

            def view(self, value: Any, *, columns: Sequence[str] | None = None) -> str:
                raise AssertionError("the output was asked for a view under --json")

            def table(
                self,
                columns: Sequence[str],
                rows: Sequence[Sequence[Any]],
                *,
                title: str | None = None,
                caption: str | None = None,
            ) -> str:
                raise AssertionError("the output was asked for a table under --json")

            def tree(self, value: Any) -> str:
                raise AssertionError("the output was asked for a tree under --json")

            def help(self, text: str) -> str:
                raise AssertionError("the output was asked for help under --json")

            def rule(self, title: str = "") -> str:
                raise AssertionError("the output was asked for a rule under --json")

            def style(self, text: str, **styles: Any) -> str:
                raise AssertionError("the output was asked for a style under --json")

            def panel(self, text: str, *, title: str | None = None) -> str:
                raise AssertionError("the output was asked for a panel under --json")

            def columns(self, items: Sequence[str]) -> str:
                raise AssertionError("the output was asked for columns under --json")

            def padding(self, text: str, *, size: int = 1) -> str:
                raise AssertionError("the output was asked for padding under --json")

            def align(self, text: str, *, where: str = "left", width: int | None = None) -> str:
                raise AssertionError("the output was asked for an alignment under --json")

            def markdown(self, text: str) -> str:
                raise AssertionError("the output was asked for Markdown under --json")

            def syntax(self, code: str, *, lexer: str = "text", line_numbers: bool = False) -> str:
                raise AssertionError("the output was asked for syntax under --json")

        app: App[Any] = App("probe", output=Refuse())

        @app.cmd
        def show(ctx: AppContext[Any]) -> dict[str, Any]:
            """Show."""
            return {"a": 1}

        code, records, out, err = run(app, "show", "--json")
        assert (code, records, out, err) == (0, [{"a": 1}], '{"a":1}\n', "")

    def test_an_output_bound_to_no_terminal_says_so(self) -> None:
        with pytest.raises(NarthexError) as caught:
            RichOutput().view({"a": 1})
        assert "bound to no terminal" in str(caught.value)

    def test_one_invocation_has_one_console(self) -> None:
        output = rich()
        assert output.console is output.console

    def test_the_help_is_the_text_wrapped_to_the_width(self) -> None:
        assert rich(width=20).help("usage: probe [options]\n\nlong line that is wrapped here\n") == (
            "usage: probe\n[options]\n\nlong line that is\nwrapped here\n"
        )

    def test_a_rule_is_a_line_with_its_title(self) -> None:
        assert rich(width=30).rule("Done") == "Done " + "─" * 25
        assert rich(width=30).rule() == "─" * 30


def cell(text: str) -> Any:
    """What a cell of a table is: a number when it reads like one, the text otherwise."""
    for number in (int, float):
        try:
            return number(text)
        except ValueError:
            continue
    return text


@pytest.fixture
def terminal() -> dict[str, Any]:
    """The terminal of the scenario: 80 columns, no colour, Unicode."""
    return {}


@given("a terminal without Unicode")
def a_terminal_without_unicode(terminal: dict[str, Any]) -> None:
    terminal["unicode"] = False


@when("Rich shows the records:", target_fixture="shown")
def rich_shows_the_records(terminal: dict[str, Any], datatable: list[list[str]]) -> str:
    header, *rows = datatable
    return rich(**terminal).view([dict(zip(header, (cell(item) for item in row), strict=True)) for row in rows])


@when("Rich shows the record:", target_fixture="shown")
def rich_shows_the_record(terminal: dict[str, Any], datatable: list[list[str]]) -> str:
    return rich(**terminal).view({key: value for key, value in datatable})


@then("the output is:")
def the_output_is(shown: str, docstring: str) -> None:
    assert shown == docstring.rstrip("\n")
