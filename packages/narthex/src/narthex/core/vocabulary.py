"""Vocabulary: the flag, environment and display names derived from a declaration, and the fixed words of the framework."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class _GlobalOption:
    """One root option, with the parser properties and the help row derived from it."""

    name: str
    help: str
    aliases: tuple[str, ...] = ()
    value: str | None = None
    version: bool = False


_GLOBAL_OPTIONS = (
    _GlobalOption("--help", "Show this help and exit.", aliases=("-h",)),
    _GlobalOption("--json", "Write records as NDJSON, one JSON document per line."),
    _GlobalOption("--table", "Lay records out as a table even when stdout is not a terminal."),
    _GlobalOption("--dry-run", "Run a command's plan steps without their bodies."),
    _GlobalOption("--no-input", "Never prompt; a missing input is an error."),
    _GlobalOption("--yes", "Answer every confirmation with yes.", aliases=("-y",)),
    _GlobalOption("--set", "Override one setting; may be repeated.", value="KEY=VALUE"),
    _GlobalOption("--debug", "Print a traceback when a command fails."),
    _GlobalOption("--no-color", "Write no ANSI styles."),
    _GlobalOption("--version", "Print the version of the app and exit.", version=True),
)

#: The root switches. Each is accepted before, between and after the command words.
GLOBAL_SWITCHES = tuple(option.name for option in _GLOBAL_OPTIONS if option.value is None and not option.version)
#: Short spellings of root switches.
GLOBAL_ALIASES = {alias: option.name for option in _GLOBAL_OPTIONS for alias in option.aliases}
#: Root flags that take a value; they may be repeated.
GLOBAL_VALUE_FLAGS = tuple(option.name for option in _GLOBAL_OPTIONS if option.value is not None)
#: The one root word that is read before anything is parsed, beside ``--help``: it never reaches a command.
VERSION_FLAG = next(option.name for option in _GLOBAL_OPTIONS if option.version)
#: Root flags as help and completion show them: spellings and descriptions.
GLOBAL_HELP = tuple(
    (", ".join((*option.aliases, option.name)) + (f" {option.value}" if option.value is not None else ""), option.help) for option in _GLOBAL_OPTIONS
)

#: Names the framework owns on the root app.
RESERVED_ROOT_NAMES = frozenset({"config", "agents", "shell"})
#: The first word that asks the shell service for completions instead of running a command.
COMPLETE = "__complete"

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


def valid_name(name: str) -> bool:
    """A command or sub-app name: it starts with a letter or digit and has no spaces."""
    return _NAME.match(name) is not None


def kebab(name: str) -> str:
    """``close_month`` -> ``close-month``, ``OAuthClient`` -> ``o-auth-client``."""
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1-\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", s)
    return s.replace("_", "-").lower()


def flag_name(name: str) -> str:
    """``min_total`` -> ``--min-total``."""
    return "--" + name.replace("_", "-")


def env_prefix(app_name: str) -> str:
    """``my-app`` -> ``MY_APP``: the prefix of the environment variables that carry settings."""
    return re.sub(r"[^A-Za-z0-9]+", "_", app_name).upper()


def humanize(name: str) -> str:
    """``invoice_id`` -> ``Invoice id``: the last resort for a prompt label."""
    return name.replace("_", " ").replace("-", " ").capitalize()
