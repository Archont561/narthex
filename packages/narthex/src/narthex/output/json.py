"""JSON records shared by the Python output port and its frontends.

The Rust core writes the same compact NDJSON form itself.  This helper stays
Python-owned because handlers, generator records and MCP results still cross
through Python objects before they become JSON.
"""

from __future__ import annotations

import json
from typing import Any

from ..core.codecs import codec
from ..core.errors import OutputError


def json_line(value: Any) -> str:
    """One record as one compact JSON document."""
    try:
        data = codec.json_of(value)
    except RecursionError:
        raise OutputError("cannot encode a value that contains itself") from None
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


__all__ = ["json_line"]
