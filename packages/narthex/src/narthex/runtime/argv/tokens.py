"""Token classification shared by command walking and argparse."""

from __future__ import annotations

import re

from ...core.reflect import near
from ...core.vocabulary import GLOBAL_ALIASES, GLOBAL_SWITCHES, GLOBAL_VALUE_FLAGS, VERSION_FLAG

#: The flags that ask for the help of the node they stand under, wherever they stand.
HELP_FLAGS = ("--help", "-h")

#: Root switches and value flags used for near-match diagnostics.
NEAR = (*GLOBAL_SWITCHES, VERSION_FLAG, *GLOBAL_ALIASES, *GLOBAL_VALUE_FLAGS)

_NEGATIVE = re.compile(r"-\.?\d")


def is_option(token: str) -> bool:
    """True for a token that is an option word: starts with a dash and is not a negative number."""
    return token.startswith("-") and _NEGATIVE.match(token) is None


def unknown_option(name: str) -> str:
    """What to say about an option the root does not have, with its near-match suggestion."""
    close = near(name, NEAR)
    if close:
        return f"unknown option {name}; did you mean {close}?"
    return f"unknown option {name}; the root flags are listed in --help, and a command's own options go after its name"
