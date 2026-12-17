"""Small helpers that know nothing about the framework: what several modules need and none of them owns."""

from __future__ import annotations

from typing import Any, TypeGuard


def isatty(stream: Any) -> bool:
    """True when ``stream`` is a terminal."""
    try:
        return bool(stream.isatty())
    except Exception:
        return False


def _a_list(value: Any) -> TypeGuard[list[Any]]:
    return isinstance(value, list)


def listed(value: Any) -> list[Any]:
    """The entries of a list; anything else is no list at all."""
    return value if _a_list(value) else []


def text(value: Any) -> str | None:
    """``value`` when it is text, else ``None``."""
    return value if isinstance(value, str) else None
