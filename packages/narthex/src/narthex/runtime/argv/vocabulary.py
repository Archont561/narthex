"""The words the parser and the walk agree on: one import, so the two halves cannot drift apart.

They live apart from both ``narthex.runtime.argv.selection`` and
``narthex.runtime.argv.parsing`` because each of the two needs all of them and neither
may import the other: selection walks the line, parsing gives what is left to argparse.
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
