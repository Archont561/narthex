"""How a failure is printed: a tree under the program name in text mode, one JSON object under ``--json``.

A handler raises; the engine prints once and picks the exit code. Nothing here
writes to stdout: a failure is a diagnostic and belongs on stderr. In text mode
the failure is a tree under the program name: ``error``, then ``hint`` and
``caused by`` when there are any, drawn by the output of the app.
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import TYPE_CHECKING, Any, TextIO

from ..core.errors import NarthexError, StartupError, exit_code_of, failure_body, first_leaf

if TYPE_CHECKING:
    from .ports import Output


def _failure_nodes(exc: BaseException, ctx: Any) -> dict[str, Any] | list[str]:
    """A failure as tree nodes: ``error``, then ``hint`` and ``caused by`` when there are any."""
    leaf = first_leaf(exc)
    if isinstance(leaf, KeyboardInterrupt):
        return ["interrupted"]
    if isinstance(leaf, NarthexError) and type(leaf).render is not NarthexError.render and ctx is not None:
        try:
            rendered = leaf.render(ctx)
        except Exception:
            rendered = ""
        if rendered:
            return {"error": rendered}
    if isinstance(leaf, StartupError):
        nodes: dict[str, Any] = {"error": {"startup failed": list(leaf.errors)}}
    else:
        label = "" if isinstance(leaf, NarthexError) else f"{type(leaf).__name__}: "
        nodes = {"error": f"{label}{leaf}"}
    if isinstance(leaf, NarthexError) and leaf.hint is not None:
        nodes["hint"] = leaf.hint
    if leaf.__cause__ is not None:
        nodes["caused by"] = f"{type(leaf.__cause__).__name__}: {leaf.__cause__}"
    return nodes


def report(
    prog: str,
    exc: BaseException,
    *,
    json_mode: bool,
    output: Output,
    debug: bool = False,
    ctx: Any = None,
    stream: TextIO | None = None,
) -> int:
    """Write one failure to stderr and return its exit code: a tree of what went wrong, or one JSON object."""
    out = sys.stderr if stream is None else stream
    code = exit_code_of(exc)
    if isinstance(first_leaf(exc), (BrokenPipeError, SystemExit)):
        return code
    if json_mode:
        print(json.dumps({"error": failure_body(exc)}, ensure_ascii=False), file=out)
    else:
        print(output.tree({prog: _failure_nodes(exc, ctx)}), file=out)
    if debug:
        traceback.print_exception(exc, file=out)
    return code
