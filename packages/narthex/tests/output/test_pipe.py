"""What a record is when nothing is going to lay it out: TSV for a pipe, a table for a terminal.

The rule these pin is the one that made the feature necessary: ``demo rows | cut
-f2`` gave ``|----+|``, because a box drawn for a person was written to a pipe
that has no idea what a box is.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from narthex import App, AppContext, Option
from narthex.output.tsv import field, records, row
from narthex.testing import run

TEMPLATES = Path(__file__).parent / "fixtures" / "templates"


def demo() -> App[Any]:
    """An app with a table, a single record, scalars and a value with a codec of its own."""
    app: App[Any] = App("demo")

    @app.cmd
    def rows() -> list[dict[str, Any]]:
        """Three rows."""
        return [{"id": 1, "name": "alpha"}, {"id": 2, "name": "beta"}]

    @app.cmd
    def one() -> dict[str, Any]:
        """One record."""
        return {"amount": 10, "state": "open"}

    @app.cmd
    def names() -> list[str]:
        """Scalars."""
        return ["a", "b"]

    @app.cmd
    def note(*, text: str = Option("x")) -> str:
        """A string, which is one value and not a record."""
        return text

    return app


class TestTheFormat:
    """``records`` and its pieces, without an app."""

    def test_a_list_of_records_is_a_header_and_a_line_each(self) -> None:
        assert records([{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]) == "id\tname\n1\ta\n2\tb"

    def test_a_single_record_is_a_name_and_a_value_a_line(self) -> None:
        """The shape ``env`` has: a caller reading one record still holds the names of what it reads."""
        assert records({"amount": 10, "state": "open"}) == "amount\t10\nstate\topen"

    def test_a_list_of_scalars_is_one_value_a_line(self) -> None:
        assert records(["a", "b"]) == "a\nb"

    def test_a_string_is_one_value_and_not_a_table(self) -> None:
        """A string is already text: it needs no laying out, so the pipe changes nothing."""
        assert records("hello") is None
        assert records(42) is None

    def test_a_tab_or_a_newline_in_a_value_is_escaped(self) -> None:
        """A field is separated by a tab and a record by a newline, so neither may appear *inside* one."""
        assert field("a\tb") == "a\\tb"
        assert field("a\nb") == "a\\nb"
        assert field("a\\b") == "a\\\\b"
        # two fields, so exactly one separator tab: the tab that was inside the value is not one
        written = row(["a\tb", "c"])
        assert written.count("\t") == 1, written
        assert len(row(["a\nb", "c"]).splitlines()) == 1

    def test_a_nested_value_is_written_the_way_a_cell_writes_it(self) -> None:
        assert row([[1, 2], {"a": 1}]) == "1, 2\ta=1"

    def test_a_column_the_caller_names_and_no_record_has_is_empty(self) -> None:
        assert records([{"id": 1}], columns=["id", "missing"]) == "id\tmissing\n1\t"

    def test_a_header_can_be_turned_off(self) -> None:
        assert records([{"id": 1}], header=False) == "1"

    def test_an_empty_list_is_no_lines(self) -> None:
        assert records([]) == ""

    def test_a_value_with_a_codec_is_text_and_not_a_record(self) -> None:
        """A dataclass with a codec says what it is; calling it a record would throw the codec away."""
        from dataclasses import dataclass

        from narthex.core.codecs import codec

        @dataclass
        class Money:
            amount: str

        @codec(Money)
        def money_text(value: Money) -> str:
            return f"${value.amount}"

        assert records(Money("1.50")) is None
        assert records([{"price": Money("1.50")}]) == "price\n$1.50"


class TestThroughAnApp:
    """The engine's choice: which of the two it writes, and when."""

    def test_a_pipe_gets_tab_separated_values(self) -> None:
        result = run(demo(), "rows", tty=False)
        assert result.out == "id\tname\n1\talpha\n2\tbeta\n"

    def test_cut_takes_a_column_out_of_it(self) -> None:
        """The whole point, stated as the thing a caller does with it."""
        result = run(demo(), "rows", tty=False)
        assert [line.split("\t")[1] for line in result.out.splitlines()] == ["name", "alpha", "beta"]

    def test_a_terminal_gets_the_table(self) -> None:
        result = run(demo(), "rows", tty=True)
        assert "┌" in result.out or "+" in result.out
        assert "\t" not in result.out

    def test_one_record_on_a_pipe_keeps_its_field_names(self) -> None:
        assert run(demo(), "one", tty=False).out == "amount\t10\nstate\topen\n"

    def test_one_record_on_a_terminal_keeps_the_names(self) -> None:
        assert "amount" in run(demo(), "one", tty=True).out

    def test_a_scalar_is_the_same_under_a_pipe(self) -> None:
        """There is nothing to lay out about one string, so the pipe changes nothing."""
        piped = run(demo(), "note", "--text", "hi", tty=False).out
        assert piped == run(demo(), "note", "--text", "hi", tty=True).out == "hi\n"

    def test_a_list_of_scalars_is_one_a_line(self) -> None:
        assert run(demo(), "names", tty=False).out == "a\nb\n"

    def test_json_is_the_same_document_whatever_the_stream(self) -> None:
        """``--json`` is a different question with a different answer; the pipe never overrides it.

        One document per *record the handler returned*: a handler that returned a
        list returned one value, and JSON says so. A handler that yields writes a
        line per yield, which is the form a stream has.
        """
        piped = run(demo(), "--json", "rows", tty=False)
        drawn = run(demo(), "--json", "rows", tty=True)
        assert piped.out == drawn.out, "--json is not a rendering choice"
        assert piped.out == '[{"id":1,"name":"alpha"},{"id":2,"name":"beta"}]\n'
        assert run(demo(), "--json", "one", tty=False).out == '{"amount":10,"state":"open"}\n'

    def test_table_asks_for_the_table_anyway(self) -> None:
        """A caller that wants the box over a pipe says so."""
        result = run(demo(), "--table", "rows", tty=False)
        assert "\t" not in result.out
        assert "alpha" in result.out

    def test_table_is_a_root_flag_and_is_documented(self) -> None:
        result = run(demo(), "--help")
        assert "--table" in result.out


class TestTheRuleItFollows:
    """A record is one line when piped; a custom renderer's choice is not overridden."""

    def test_a_renderer_of_the_apps_own_is_not_overridden_by_a_pipe(self) -> None:
        """The rule is about the *built-in* view. An app that renders a type chose its own text."""
        app: App[Any] = App("shop", templates=(TEMPLATES,))

        @app.renderer(dict)
        def render_row(ctx: AppContext[Any], value: dict[str, Any]) -> str:
            """Render the row from its template."""
            return ctx.render_template("row.txt.j2", value=value)

        @app.cmd
        def thing() -> dict[str, Any]:
            """Thing."""
            return {"id": 7}

        drawn = run(app, "thing", tty=True).out
        piped = run(app, "thing", tty=False).out
        assert drawn == piped == "record 7\n", "a renderer's text is the same on either stream"

    def test_an_empty_record_list_is_no_output_at_all(self) -> None:
        app: App[Any] = App("empty")

        @app.cmd
        def nothing() -> list[Any]:
            """Nothing."""
            return []

        assert run(app, "nothing", tty=False).out == ""


@pytest.mark.parametrize("tty", [True, False])
def test_the_records_are_the_same_either_way(tty: bool) -> None:
    """Only the *text* changes: what a handler returned is one thing however it is written."""
    assert run(demo(), "rows", tty=tty).records == [[{"id": 1, "name": "alpha"}, {"id": 2, "name": "beta"}]]


@pytest.mark.parametrize("tty", [True, False])
def test_a_handler_that_yields_writes_a_line_per_yield(tty: bool) -> None:
    """That is where NDJSON comes from: a generator is many records, and each takes the same road out."""
    app: App[Any] = App("stream")

    @app.cmd
    def each() -> Iterator[dict[str, int]]:
        """Three."""
        for number in (1, 2, 3):
            yield {"n": number}

    piped = run(app, "--json", "each", tty=tty)
    assert piped.out == '{"n":1}\n{"n":2}\n{"n":3}\n'
    assert piped.records == [{"n": 1}, {"n": 2}, {"n": 3}]
    # each yield is a record of its own, so each keeps its own name: a stream of records, not raw cells
    assert run(app, "each", tty=False).out == "n\t1\nn\t2\nn\t3\n"
