"""The invoices app's settings: one model, layered from defaults to ``--set``.

``examples/invoice-rs/src/settings.rs`` declares the same model for the Rust
twin -- same fields, same order, same defaults, same help, same secret -- so
``invoice config`` answers alike whichever face runs it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from narthex import Settings

#: Where the global layer reads: ``~/.config/narthex/invoice.toml``.
GLOBAL = Path.home() / ".config" / "narthex" / "invoice.toml"


@dataclass(frozen=True)
class Prefs:
    """What the ledger is read with, and what ``invoice config`` prints."""

    debug: bool = field(default=False, metadata={"help": "Verbose logging"})
    currency: str = field(default="EUR", metadata={"help": "The currency amounts are written in"})
    workers: int = field(default=4, metadata={"help": "How many invoices are read at once"})
    tags: list[str] = field(default_factory=list, metadata={"help": "Labels every invoice carries"})
    token: str = field(default="", metadata={"secret": True})


#: The model of the invoices app, with the global layer at :data:`GLOBAL`.
settings = Settings(Prefs, global_path=GLOBAL, file_format="toml")
