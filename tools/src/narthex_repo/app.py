"""The ``narthex-repo`` app: this repository's automation commands.

The instance lives here, separate from its command modules: each module under
``narthex_repo.commands`` declares its handlers on a plain group, and this
module mounts them flat, so a command's path is its own name. It is also the
composition root: importing it wires the providers to the adapters, which is
the only place the two layers meet. ``main`` is what the ``python -m
narthex_repo.<module>`` entry points call.
"""

from __future__ import annotations

from typing import Any, NoReturn

from narthex import App
from narthex_repo.adapters.crossgrain import SubprocessCrossgrain
from narthex_repo.commands.docs import group as docs
from narthex_repo.providers.crossgrain import wire_crossgrain

app: App[Any] = App(
    "narthex-repo",
    help="This repository's automation: check its docs, render its policies, ship its releases.",
)

app.include(docs, flatten=True)
wire_crossgrain(SubprocessCrossgrain())


def main(argv: list[str] | None = None) -> NoReturn:
    """Run the command line and exit with its code."""
    app.run(argv)
