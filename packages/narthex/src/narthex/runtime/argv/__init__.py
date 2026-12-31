"""Command resolution and argument parsing, on top of ``argparse``.

``resolve`` walks the tokens and names the node they point at: a sub-app word
descends, a command word ends the walk, and the root flags are stepped over wherever
they stand. The first option that is neither a root flag nor one the command under the
node declares ends the walk, and ``resolve`` refuses it by name — a misspelling of
``--json`` is a usage error, not a word quietly dropped.

``parse`` then gives what is left to ``Parser``, an
``argparse.ArgumentParser`` subclass that raises ``UsageError`` instead of
printing and exiting. argparse collects the tokens; the framework converts them
afterwards, in the order its messages are defined.

``cursor`` is the same walk for a line that is still being typed: it never raises,
keeps walking past an option it cannot place yet, and says what the last word is — a
name, a flag, the value of an input, or nothing. Completion is then the parser's
answer, not a second parser.

The walk, argparse implementation, shared tokens, and vocabulary are separate modules
so their dependencies point downward; this package remains the face the rest of the
framework imports.
"""

from __future__ import annotations

from .parsing import parse, resolve
from .selection import Walk, cursor, is_option, options_in, walk
from .vocabulary import SENTINEL

__all__ = ["SENTINEL", "Walk", "cursor", "is_option", "options_in", "parse", "resolve", "walk"]
