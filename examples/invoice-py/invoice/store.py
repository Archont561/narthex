"""The data: a JSON file of invoices, and the four operations the commands need.

It is deliberately a plain function per operation rather than a class: the
framework's DI resolves callables, and a module of functions needs no
scaffolding to be provided by ``Depends``. What a class would buy -- state --
is exactly what this app does not keep in memory.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from narthex import Conflict, NotFound

if TYPE_CHECKING:
    from pathlib import Path

#: The states an invoice moves through, in the order it moves through them.
STATES = ("draft", "open", "paid")


@dataclass(frozen=True)
class Invoice:
    """One invoice, as this app stores it."""

    id: int
    customer: str
    amount: float
    state: str = "draft"


class Store:
    """The invoices of one file, read and written whole: small enough that it is honest."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> list[Invoice]:
        if not self.path.exists():
            return []
        data: list[dict[str, Any]] = json.loads(self.path.read_text(encoding="utf-8"))
        return [Invoice(**item) for item in data]

    def _write(self, invoices: list[Invoice]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([invoice.__dict__ for invoice in invoices], indent=2) + "\n", encoding="utf-8")

    def all(self, *, state: str | None = None) -> list[Invoice]:
        """Every invoice, of one state when one is named."""
        return [invoice for invoice in self._read() if state is None or invoice.state == state]

    def get(self, number: int) -> Invoice:
        """One invoice, or a ``NotFound`` that names it."""
        for invoice in self._read():
            if invoice.id == number:
                return invoice
        raise NotFound(f"there is no invoice {number}", hint="run `invoice list` to see the ones there are")

    def add(self, customer: str, amount: float) -> Invoice:
        """A new invoice in ``draft``: the number is one past the highest."""
        invoices = self._read()
        invoice = Invoice(id=max([item.id for item in invoices], default=0) + 1, customer=customer, amount=amount)
        invoices.append(invoice)
        self._write(invoices)
        return invoice

    def move(self, number: int, state: str) -> Invoice:
        """Move one invoice to ``state``; a move backwards, or one it is already in, is refused."""
        invoices = self._read()
        current = self.get(number)
        if STATES.index(state) <= STATES.index(current.state):
            raise Conflict(
                f"invoice {number} is {current.state} and cannot move to {state}",
                hint=f"it is already past {state}" if STATES.index(state) < STATES.index(current.state) else f"it is already {state}",
            )
        moved = Invoice(id=current.id, customer=current.customer, amount=current.amount, state=state)
        self._write([moved if item.id == number else item for item in invoices])
        return moved
