"""The invoices app: eight commands, a sub-app, a renderer, hooks and a secret.

    invoice new "Ada Lovelace" 1200 --due 2026-01-15
    invoice list
    invoice show 1
    invoice send 1          # draft -> open
    invoice pay 1           # open -> paid
    invoice total
    invoice report
    invoice whoami --token ...

The point of the app is to be read: every feature it uses is one a real CLI
needs, and none of them is used twice for the sake of the demonstration.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from narthex import Agent, App, AppContext, Argument, Depends, Option, Outcome, Plan, Secret

from .services.store import STATES, Invoice, Store
from .settings import settings

#: Where the invoices live unless ``--file`` says otherwise.
DEFAULT_FILE = Path("invoices.json")


def get_store() -> Store:
    """The store of this run: one file, named by ``INVOICE_FILE``."""
    return Store(Path(os.environ.get("INVOICE_FILE", DEFAULT_FILE)))


app: App[AppContext[Any]] = App(
    "invoice",
    help="Keep a small ledger of invoices.",
    settings=settings,
    #: What an agent sees of this app: `invoice agents skill` and `invoice agents mcp`.
    agent=Agent(),
    #: Templates searched before the framework's own: what `summary` is rendered with.
    templates=(Path(__file__).parent / "templates",),
)


@app.before
def announce(ctx: AppContext[Any]) -> None:
    """A before hook: what every command of this app says before it runs, in a dry run only."""
    if ctx.dry:
        ctx.console.print("(dry run: nothing will be written)")


@app.after
def summarise(ctx: AppContext[Any], outcome: Outcome) -> None:
    """An after hook: a command that wrote nothing says so, so that a silent success is never a mystery."""
    if outcome.error is None and not outcome.records:
        ctx.console.print("(nothing to do)")


@dataclass(frozen=True)
class SummaryRow:
    """One summary row with its own renderer, separate from other lists the app returns."""

    customer: str
    count: int
    amount: float


@app.renderer(SummaryRow)
def summary_text(ctx: AppContext[Any], value: SummaryRow) -> str:
    """Render a summary row with the app's Jinja2 template."""
    return ctx.render_template("summary.txt.j2", value=value)


@app.renderer(Invoice)
def invoice_text(ctx: AppContext[Any], invoice: Invoice) -> str:
    """How one invoice reads to a person: the text view this app declares for its own shape.

    On a pipe this text is still what a caller gets -- a renderer is the app's
    own decision, and the framework does not overrule it. That is why the app
    gives its shapes a ``--json`` they can be read by instead: see ``README``.
    """
    due = "" if invoice.state == "paid" else " — outstanding"
    return f"#{invoice.id:<4} {invoice.customer:<20} {invoice.amount:>10.2f}  {invoice.state}{due}"


@app.cmd
def new(
    customer: str = Argument(),
    amount: float = Argument(),
    *,
    as_draft: bool = Option(False, help="Leave it in draft instead of opening it."),
    plan: Plan,
    store: Store = Depends(get_store),
) -> Invoice | None:
    """Add an invoice, `open` unless `--as-draft`.

    This command *writes*, so it takes the plan: under ``--dry-run`` the steps
    are recorded and their bodies never run, which is why the plan steps are
    the writes and not the returning. A command that only reads needs no plan
    block at all.
    """
    with plan:
        # The step text names only what the caller passed in: a dry run has no
        # invoice to take an id from, because the step that would have made one
        # did not run. So the whole action is one step, which is also the truth:
        # an invoice is written once, in the state it was asked for.
        def added(customer: str, amount: float, state: str) -> Invoice:
            invoice = store.add(customer, amount)
            return invoice if state == "draft" else store.move(invoice.id, "open")

        state = "draft" if as_draft else "open"
        invoice = plan.step(f"add an invoice for {customer} ({amount:.2f}), {state}", added, customer, amount, state)
    return invoice


@app.cmd("list")
def list_invoices(
    *,
    state: str = Option(None, help=f"Only invoices that are {', '.join(STATES)}."),
    store: Store = Depends(get_store),
) -> list[Invoice]:
    """Every invoice, or every invoice of one state."""
    return store.all(state=state)


@app.cmd
def show(number: int = Argument(), *, store: Store = Depends(get_store)) -> Invoice:
    """One invoice, by number."""
    return store.get(number)


@app.cmd
def send(number: int = Argument(), *, plan: Plan, store: Store = Depends(get_store)) -> Invoice | None:
    """Send an invoice: draft to open."""
    with plan:

        def sent(number: int) -> Invoice:
            return store.move(number, "open")

        return plan.step(f"send invoice {number}", sent, number)


@app.cmd
def pay(number: int = Argument(), *, plan: Plan, store: Store = Depends(get_store)) -> Invoice | None:
    """Record that an invoice was paid: open to paid."""
    with plan:

        def settled(number: int) -> Invoice:
            return store.move(number, "paid")

        return plan.step(f"mark invoice {number} paid", settled, number)


@app.cmd
def total(*, store: Store = Depends(get_store)) -> dict[str, Any]:
    """What the ledger adds up to, by state."""
    invoices = store.all()
    by_state = {state: sum(invoice.amount for invoice in invoices if invoice.state == state) for state in STATES}
    return {"invoices": len(invoices), **{f"total_{state}": amount for state, amount in by_state.items()}}


@app.cmd
def report(*, store: Store = Depends(get_store)) -> list[dict[str, Any]]:
    """A row per customer, as the framework lays a row out: a table, or TSV on a pipe."""
    return [{"customer": row.customer, "count": row.count, "amount": row.amount} for row in _by_customer(store.all())]


#: An agent has no way to hand a command a required secret, so this one is not
#: on the agent surface: `mcp=False` is the answer, not a defaulted token.
@app.cmd(mcp=False)
def whoami(*, token: Secret[str] = Option(env="INVOICE_TOKEN", help="The API token.")) -> dict[str, str]:
    """Who the token says you are. The token never appears in the output, and never on the command line."""
    return {"user": "demo", "token_length": str(len(token.expose()))}


def _by_customer(invoices: list[Invoice]) -> list[SummaryRow]:
    """The rows both ``report`` and ``summary`` are made of: one per customer."""
    rows: dict[str, SummaryRow] = {}
    for invoice in invoices:
        row = rows.get(invoice.customer) or SummaryRow(customer=invoice.customer, count=0, amount=0.0)
        rows[invoice.customer] = SummaryRow(customer=row.customer, count=row.count + 1, amount=row.amount + invoice.amount)
    return [*rows.values()]


@app.cmd
def summary(*, store: Store = Depends(get_store)) -> list[SummaryRow]:
    """What each customer owes, laid out by a template of this app's own.

    ``report`` writes rows for a program; ``summary`` writes the same rows
    through a Jinja2 template, because the shape of a printed summary is a
    design decision the app makes and not one the framework should guess at.
    """
    return _by_customer(store.all())


def main() -> None:
    """The ``invoice`` console script.

    A function of no arguments rather than ``app.run`` directly: an entry point is
    written ``module:callable``, and ``app.run`` is a bound method of an object
    the entry point cannot name.
    """
    app.run()
