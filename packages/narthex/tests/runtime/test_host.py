"""What the CLI host draws on a terminal: progress lines, console lines and rules.

The host draws with Rich, and progress only when stderr is a terminal. Run
from the project root::

    pytest
"""

from __future__ import annotations

import io
import os
from typing import TYPE_CHECKING, Any

import pytest

from narthex import App, AppContext

if TYPE_CHECKING:
    from tests.support import Run

WIDTH = {"COLUMNS": "60"}
"""The terminal the command runs on."""

HIDE_CURSOR = "\x1b[?25l"
"""What a terminal is sent to hide the cursor while a progress line is live."""

SHOW_CURSOR = "\x1b[?25h"
"""What it is sent to show it again."""


def progress_app() -> App[Any]:
    """An app whose command draws a bar, a spinner, a console line and a rule, with markup in their text."""
    app: App[Any] = App("probe")

    @app.cmd
    def work(ctx: AppContext[Any]) -> str:
        """Work."""
        with ctx.progress("Downloading [bold]files[/bold]", total=2) as bar:
            bar.advance()
            bar.advance()
        with ctx.progress("Thinking") as spin:
            spin.advance()
            spin.label("Still [i]thinking[/i]")
        ctx.console.print("done")
        ctx.console.rule("Finished")
        return "ok"

    return app


def on_a_terminal(app: App[Any], *argv: str) -> tuple[int, str]:
    """Run one command line with stderr on a pseudo-terminal: its exit code and what was written to that terminal."""
    master, slave = os.openpty()
    os.set_blocking(master, False)
    with os.fdopen(slave, "w", buffering=1, encoding="utf-8") as err:
        code, _ = app.invoke(argv, stdout=io.StringIO(), stderr=err, stdin=io.StringIO(), env=WIDTH, cwd=".", interactive=False)
        err.flush()
        written = b""
        try:
            while chunk := os.read(master, 65536):
                written += chunk
        except BlockingIOError:
            pass
    os.close(master)
    return code, written.decode("utf-8", "replace")


@pytest.fixture(scope="module")
def drawn() -> tuple[int, str]:
    """One run of ``probe work`` on a terminal: its exit code and what the host drew."""
    return on_a_terminal(progress_app(), "work")


class TestOnATerminal:
    """With stderr on a terminal, the host draws every progress line and console line with Rich."""

    def test_the_command_ran(self, drawn: tuple[int, str]) -> None:
        assert drawn[0] == 0

    def test_a_bar_shows_its_count_and_its_label(self, drawn: tuple[int, str]) -> None:
        assert "━" in drawn[1]
        assert "2/2" in drawn[1]
        assert "Downloading [bold]files[/bold]" in drawn[1]  # the label is data: markup in it is printed as it is

    def test_a_spinner_is_drawn_for_work_with_no_total(self, drawn: tuple[int, str]) -> None:
        assert "Thinking" in drawn[1]
        assert "Still [i]thinking[/i]" in drawn[1]

    def test_the_cursor_is_hidden_while_a_line_is_live_and_shown_again(self, drawn: tuple[int, str]) -> None:
        assert drawn[1].count(HIDE_CURSOR) == 2
        assert drawn[1].count(SHOW_CURSOR) == 2

    def test_a_progress_line_is_gone_when_the_command_is_over(self, drawn: tuple[int, str]) -> None:
        after = drawn[1].rsplit(SHOW_CURSOR, 1)[1]
        assert "Downloading" not in after
        assert "Thinking" not in after
        assert "done" in after
        assert "Finished" in after


class TestOffATerminal:
    """With stderr on a stream, nothing is drawn but the console lines."""

    def test_only_the_console_lines_are_written(self, run: Run) -> None:
        code, records, out, err = run(progress_app(), "work")
        assert (code, records, out) == (0, ["ok"], "ok\n")
        assert err == "done\nFinished " + "-" * 71 + "\n"
