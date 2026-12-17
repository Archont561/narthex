"""``Origin``: where the value of an input came from, in a record that cannot leak it.

A command that has to say what it acted on -- an audit line, a ``--explain``, a
log entry -- needs the *source* of each value and not the value. A record with
no value field is one you can hand to any of those without checking whether it
carries a secret::

    for origin in ctx.origins:
        log.info("%s came from %s", origin.name, origin.source)

The source is one of ``SOURCES``, and the order of that tuple is the order
of precedence: a token beats the environment, the environment beats the
default, and a prompt is what is left for a required input with neither.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

#: Every source a value can come from, in the order they win: the first present one is the value.
SOURCES = ("token", "env", "default", "prompt")

#: One of ``SOURCES``.
Source = Literal["token", "env", "default", "prompt"]


@dataclass(frozen=True)
class Origin:
    """Where one input's value came from.

    ``name`` is the input's name, as the handler declares it. ``secret`` says
    whether the value was a ``Secret``, so a consumer
    knows not to go looking for it even though there is nothing here to find.
    """

    name: str
    source: Source
    secret: bool = False

    def __post_init__(self) -> None:
        """Refuse a source that is not one of ``SOURCES``: a record that guesses is worse than none."""
        if self.source not in SOURCES:
            raise ValueError(f"Origin.source must be one of {list(SOURCES)}, not {self.source!r}")
