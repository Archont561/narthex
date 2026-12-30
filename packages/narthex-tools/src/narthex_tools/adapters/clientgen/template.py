"""Render one of the language-specific client templates."""

from __future__ import annotations

from typing import Any

from narthex_tools.adapters.template import render

_TEMPLATES = {"python": "client.py.j2", "typescript": "client.ts.j2", "rust": "client.rs.j2"}


def render_client_template(target: str, /, **context: Any) -> str:
    """Render a packaged client template without importing the app runtime."""
    if target not in _TEMPLATES:
        raise ValueError(f"unknown client template {target!r}; choose from {sorted(_TEMPLATES)}")
    text = render(f"cli/clientgen/{_TEMPLATES[target]}", **context)
    return text.rstrip("\n") + "\n"


__all__ = ["render_client_template"]
