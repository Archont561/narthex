"""narthex: a CLI framework where the app is the source of truth.

    from narthex import App, AppContext, Argument, Depends, Field, Option

An ``App`` declares commands (``@app.cmd``), renderer functions for the text
view of a data shape (``@app.renderer``; call ``ctx.render_template(...)`` to
use a Jinja2 template), sub-apps (``app.include``), hooks that run around every command
(``@app.before``, ``@app.after``), settings (``Settings``) and the agent
surface (``Agent``). The engine -- ``narthex-core`` behind the PyO3 binding --
binds the command line, prompts for what is missing on a terminal, resolves
``Depends``, runs the handler and writes the records: text for a human, NDJSON
under ``--json``, an MCP tool result under ``<app> agents mcp``. ``<app> shell`` starts an interactive session, and
``<app> shell install`` sets up completion for bash, zsh, fish and PowerShell.
Rich lays out everything a human reads; ``App(..., output=...)`` takes another
implementation of the ``Output`` port for an app that lays its text out itself.

The packages behind it are the implementation:

* ``core``      what an app declares (``core.declarations``: commands, hooks,
                renderers, settings, groups), the command tree, the IR, errors, the
                conversion of a token (``core.conversion``) and the text, JSON and
                config-file form of a value (``core.codecs``)
* ``settings``  the settings service: one model layered from defaults, files, the
                environment and ``--set``, and the built-in ``config`` commands
* ``runtime``   one invocation: the binding, its host, the context, the plan
* ``output``    what the reader gets: text laid out by Rich, JSON, help
* ``agents``    what an agent sees: the agent service, the skill document, the MCP server
* ``shell``     the terminal: the shell service, completion, the session
* ``templating`` the template environment and registry for optional companion packages

The separate ``narthex-tools`` distribution supplies the developer CLI; the runtime
package never imports it. The three services — ``Settings``, ``Agent`` and ``Shell`` — are what the
built-in ``config``, ``agents`` and ``shell`` groups are made of. A command
takes one with ``Depends(get_settings)``, ``Depends(get_agent)`` or
``Depends(get_shell)``, and ``app.dependency_overrides`` replaces it in tests.
"""

import tomllib as _tomllib
from importlib.metadata import PackageNotFoundError as _PackageNotFoundError
from importlib.metadata import version as _distribution_version
from pathlib import Path as _Path

from .agents import Agent, get_agent
from .app import App
from .core.codecs import codec
from .core.conversion import converter
from .core.declarations.command_hook import Outcome
from .core.declarations.depends import Depends
from .core.declarations.field import Argument, Field, Option
from .core.declarations.group import CommandGroup
from .core.errors import Conflict, NarthexError, NotFound, OutputError, Refused, StartupError, UsageError
from .core.origin import Origin
from .core.secret import Secret
from .runtime.context import AppContext, Plan, get_host
from .settings import Settings, get_settings
from .shell import Shell, ShellKind, get_shell


def _load_version() -> str:
    """Read the source pyproject version, or installed distribution metadata."""
    pyproject = _Path(__file__).resolve().parents[2] / "pyproject.toml"
    if pyproject.is_file():
        with pyproject.open("rb") as stream:
            metadata = _tomllib.load(stream)
        project = metadata.get("project")
        if isinstance(project, dict) and project.get("name") == "narthex":
            version = project.get("version")
            if isinstance(version, str) and version:
                return version
            raise RuntimeError("packages/narthex/pyproject.toml has no static project.version")

    try:
        return _distribution_version("narthex")
    except _PackageNotFoundError as exc:
        raise RuntimeError("cannot determine Narthex version from pyproject.toml or installed metadata") from exc


__version__ = _load_version()
del _load_version

__all__ = [
    "Agent",
    "App",
    "AppContext",
    "Argument",
    "codec",
    "CommandGroup",
    "Conflict",
    "converter",
    "Depends",
    "Field",
    "NarthexError",
    "NotFound",
    "Option",
    "Origin",
    "Outcome",
    "OutputError",
    "Plan",
    "Refused",
    "Secret",
    "Settings",
    "Shell",
    "ShellKind",
    "StartupError",
    "UsageError",
    "get_agent",
    "get_host",
    "get_settings",
    "get_shell",
]
