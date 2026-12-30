"""The example's own tests: what a reader of this directory would write first.

They are also the answer to "is the framework usable?" -- every one of these is
what a person writing a CLI would actually assert, with no knowledge of the
framework's insides.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from invoice.app import app
from invoice.services.store import Invoice, Store

from narthex.testing import run


@pytest.fixture(autouse=True)
def a_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A file of its own for every test, named where the app looks for it."""
    ledger = tmp_path / "invoices.json"
    monkeypatch.setenv("INVOICE_FILE", str(ledger))
    return ledger


def lines(out: str) -> list[list[str]]:
    return [line.split("\t") for line in out.splitlines()]


def test_a_new_invoice_is_open_and_numbered_from_one() -> None:
    result = run(app, "new", "Ada", "1200")
    assert result.code == 0
    # a handler returns the Invoice it made; --json is how a program reads it
    assert result.records == [Invoice(id=1, customer="Ada", amount=1200.0, state="open")]
    assert run(app, "--json", "show", "1").out == '{"id":1,"customer":"Ada","amount":1200.0,"state":"open"}\n'


def test_the_ledger_is_a_file_that_stays_written(tmp_path: Path) -> None:
    run(app, "new", "Ada", "1200")
    store = Store(Path(str(tmp_path / "invoices.json")))
    assert [invoice.customer for invoice in store.all()] == ["Ada"]


def test_list_on_a_pipe_is_tsv_once_the_app_has_no_renderer_of_its_own() -> None:
    """This app *does* have one, so its rows keep their own text -- that is the rule, not a bug.

    ``report`` is the command that has no renderer: a row shape the framework lays
    out, and therefore the one that becomes a table for a person and TSV for a pipe.
    """
    run(app, "new", "Ada", "1200")
    run(app, "new", "Grace", "300.5", "--as-draft")
    rows = lines(run(app, "report", tty=False).out)
    assert rows[0] == ["customer", "count", "amount"]
    assert rows[1] == ["Ada", "1", "1200.0"]
    assert rows[2] == ["Grace", "1", "300.5"]


def test_a_list_on_a_terminal_uses_the_apps_own_renderer() -> None:
    run(app, "new", "Ada", "1200")
    out = run(app, "list", tty=True).out
    assert "#1" in out
    assert "Ada" in out
    assert "open" in out


def test_json_is_readable_by_a_program() -> None:
    run(app, "new", "Ada", "1200")
    result = run(app, "--json", "list")
    assert json.loads(result.out) == [{"id": 1, "customer": "Ada", "amount": 1200.0, "state": "open"}]


def test_a_draft_can_be_sent_and_a_sent_invoice_paid() -> None:
    run(app, "new", "Ada", "1200", "--as-draft")
    assert run(app, "send", "1").records == [Invoice(id=1, customer="Ada", amount=1200.0, state="open")]
    assert run(app, "pay", "1").records == [Invoice(id=1, customer="Ada", amount=1200.0, state="paid")]


def test_paying_a_paid_invoice_is_refused_and_says_why() -> None:
    run(app, "new", "Ada", "1200")
    run(app, "pay", "1")
    result = run(app, "pay", "1")
    assert result.code == 5, "a Conflict is exit 5, not a generic failure"
    assert "cannot move to paid" in result.err
    assert "it is already paid" in result.err


def test_an_invoice_that_is_not_there_is_not_found() -> None:
    result = run(app, "show", "99")
    assert result.code == 4
    assert "there is no invoice 99" in result.err


def test_total_adds_up_by_state() -> None:
    run(app, "new", "Ada", "1200")
    run(app, "new", "Grace", "300.5", "--as-draft")
    result = run(app, "total")
    assert result.records == [{"invoices": 2, "total_draft": 300.5, "total_open": 1200.0, "total_paid": 0.0}]


def test_summary_is_laid_out_by_the_apps_template() -> None:
    run(app, "new", "Ada", "1200")
    assert run(app, "summary").out == "Ada                   1200.00  (1 invoice)\n"


def test_a_secret_never_appears_in_the_output() -> None:
    result = run(app, "whoami", "--token", "CANARY-s3cr3t-7f2a")
    assert "CANARY-s3cr3t-7f2a" not in result.out + result.err
    assert result.records == [{"user": "demo", "token_length": "18"}]


def test_a_secret_may_come_from_the_environment() -> None:
    result = run(app, "whoami", env={"INVOICE_TOKEN": "abcdefg"})
    assert result.records == [{"user": "demo", "token_length": "7"}]


def test_without_a_token_it_is_a_usage_error() -> None:
    result = run(app, "whoami")
    assert result.code == 2
    assert "missing --token" in result.err


def test_a_dry_run_says_what_it_would_do_and_writes_nothing(a_ledger: Path) -> None:
    result = run(app, "--dry-run", "new", "Ada", "1200")
    assert result.code == 0
    assert "dry run" in result.err
    assert "would add an invoice for Ada (1200.00), open" in result.out
    assert not a_ledger.exists()


def test_the_ledger_is_written_the_way_the_other_app_writes_it(a_ledger: Path) -> None:
    """One file, two apps: `examples/invoice-rs` asserts these exact bytes too.

    The differential run compares the ledgers as one of its four channels, so
    the format is a contract between the two examples and not an accident of
    whichever one wrote last.
    """
    run(app, "--json", "new", "Ada", "1200")
    assert a_ledger.read_text(encoding="utf-8") == (
        '[\n  {\n    "id": 1,\n    "customer": "Ada",\n    "amount": 1200.0,\n    "state": "open"\n  }\n]\n'
    )


def test_report_on_a_pipe_is_the_tsv_the_other_app_writes() -> None:
    """The framework's own layout, byte for byte -- the channel the harness compares."""
    run(app, "new", "Ada", "1200")
    run(app, "new", "Grace", "300.5", "--as-draft")
    assert run(app, "report", tty=False).out == "customer\tcount\tamount\nAda\t1\t1200.0\nGrace\t1\t300.5\n"
