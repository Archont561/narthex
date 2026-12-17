"""The optional runtime dependencies, and what to install when one is missing.

``narthex`` imports nothing at module scope that an app may not have. Rich,
Jinja2 and the MCP SDK load only when an app uses their feature -- when a table
is laid out, a template rendered, or an agent served. An app that prints plain
strings needs none of them, so the runtime declares these extras:

    pip install narthex[templates]   # Jinja2: ctx.render_template(...)
    pip install narthex[rich]        # Rich: the table and tree layouts
    pip install narthex[agents]      # the MCP SDK: Agent()

The developer CLI and generators belong to the separate ``narthex-tools``
distribution. It depends on the runtime extras it needs; ``narthex`` has no
``toolchain`` extra and does not own the ``narthex`` console script.

The point of the module is the failure. ``ImportError: No module named 'jinja2'``
from four layers down gives the reader no reason to think that a ``narthex``
extra would fix it. ``missing`` builds the error that says so, and
``require`` is the same thing for a call site that imports lazily.
"""

from __future__ import annotations

from typing import Any

#: The extra each optional package belongs to, and what that extra is for.
EXTRAS = {
    "jinja2": ("templates", "rendering a Jinja2 template"),
    "rich": ("rich", "laying text out as a table or a tree"),
    "mcp": ("agents", "serving the app to an agent over MCP"),
}


def missing(module: str) -> ImportError:
    """The error to raise for an absent ``module``, naming the extra that carries it.

    ``module`` may be dotted (``mcp.server.stdio``); the extra is looked up by
    its first part, because that is the package a name is installed as. A
    module with no extra of its own gets the plain message: it is a bug in this
    package, not something a user can install their way out of.
    """
    extra = EXTRAS.get(module.split(".")[0])
    if extra is None:
        return ImportError(f"{module} is not installed, and narthex has no extra that provides it")
    name, why = extra
    return ImportError(f"{module.split('.')[0]} is not installed, which narthex needs only for {why}: pip install narthex[{name}]")


def require(module: str) -> Any:
    """Import ``module``, or raise the error ``missing`` describes."""
    try:
        return __import__(module, fromlist=["_"])
    except ImportError as exc:
        raise missing(module) from exc
