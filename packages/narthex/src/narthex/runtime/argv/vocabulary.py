"""The words the parser and the walk agree on: one import, so the two halves cannot drift apart.

They live apart from the token and parser modules because both the walker and
argparse need them. Command-path resolution and completion may depend on those
lower levels, but the lower levels never depend back on them.
"""

from __future__ import annotations

import argparse

SUPPRESS = argparse.SUPPRESS
GLOBALS = "_globals"
SETS = "_sets"
#: The end-of-options marker: later words can only be values, not switches.
END_OF_OPTIONS = "--"
#: The token completion puts in place of the word being typed: one no command line can hold.
SENTINEL = "\x00narthex-cursor\x00"


def argparse_word(token: str, index: int, end: int | None, *, has_variadic: bool) -> str:
    """Make post-``--`` words inert for argparse's version-dependent intermix passes.

    The framework restores the user's original spelling from its position map after
    parsing; this avoids Python 3.11 consuming an option after ``--`` as a command flag.
    """
    if has_variadic and end is not None and end < index:
        return f"narthex-after-end-{index}"
    return token
