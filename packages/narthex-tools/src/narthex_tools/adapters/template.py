"""A small Jinja renderer for packaged tool templates.

Providers may inject Narthex's renderer to retain project overrides.  This
default keeps adapters independent of Narthex while producing the same template
environment settings for the bundled resources.
"""

from __future__ import annotations

import shlex
from typing import TYPE_CHECKING, Any

from jinja2 import ChoiceLoader, Environment, FileSystemLoader, PackageLoader, PrefixLoader, StrictUndefined

if TYPE_CHECKING:
    from pathlib import Path


def _pad(value: Any, width: int) -> str:
    return str(value).ljust(width)


def _backtick(value: Any) -> str:
    return f"`{value}`"


def _metavar(value: Any) -> str:
    import re

    return re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_").upper()


def _shquote(value: Any) -> str:
    return shlex.quote(str(value))


def environment(*, overrides: tuple[Path, ...] | list[Path] = ()) -> Environment:
    """Build the Jinja environment for packaged text templates."""
    # Keep the logical ``cli/...`` names stable for existing template overrides;
    # only their packaged physical location moved under ``adapters/templates``.
    builtin = PrefixLoader(
        {
            "cli": PackageLoader("narthex_tools.adapters", "templates"),
            "narthex": PrefixLoader({"cli": PackageLoader("narthex_tools.adapters", "templates")}),
        }
    )
    loader = ChoiceLoader([FileSystemLoader([str(path) for path in overrides]), builtin])
    env = Environment(
        loader=loader,
        autoescape=False,  # noqa: S701  # The bundled templates produce Python and text, not HTML.
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
    )
    env.filters.update({"pad": _pad, "backtick": _backtick, "metavar": _metavar, "shquote": _shquote})
    return env


def render(template: str, /, *, overrides: tuple[Path, ...] | list[Path] = (), **context: Any) -> str:
    """Render one packaged template with the supplied context."""
    return environment(overrides=overrides).get_template(template).render(**context)


__all__ = ["environment", "render"]
