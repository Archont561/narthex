"""Render one of the language-specific client templates."""

from __future__ import annotations

from typing import Any

_TEMPLATES = {"python": "client.py.j2", "typescript": "client.ts.j2", "rust": "client.rs.j2"}


def render_client_template(target: str, /, **context: Any) -> str:
    """Render a packaged client template, keeping Jinja lazy for app imports."""
    if target not in _TEMPLATES:
        raise ValueError(f"unknown client template {target!r}; choose from {sorted(_TEMPLATES)}")

    from narthex.templating.environment import render

    text = render(f"narthex/cli/clientgen/{_TEMPLATES[target]}", **context)
    return text.rstrip("\n") + "\n"
