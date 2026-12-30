"""The manifest, read: what a client generator needs to know about an app.

The document is the input, and it is the only input -- nothing here imports the
app, so a client can be generated from a manifest checked into a repository years
ago. What is read is the *command line*: each command's path, its inputs, and the
type it says it returns.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from narthex_tools.services.ir import version as ir_version

#: `Literal['a', 'b']` or `str | None` -- enough of the type grammar to be useful.
_LITERAL = re.compile(r"^Literal\[(.+)\]$")
_OPTIONAL = re.compile(r"^(.*) \| None$")


def split_type(text: str) -> tuple[str, bool]:
    """`str | None` -> ("str", True); `str` -> ("str", False)."""
    match = _OPTIONAL.match(text)
    if match:
        return match.group(1), True
    return text, False


def literal_values(text: str) -> list[str] | None:
    """The values of a `Literal[...]` type, or None."""
    match = _LITERAL.match(text)
    if not match:
        return None
    return [part.strip().strip("'\"") for part in match.group(1).split(",")]


@dataclass(frozen=True)
class Param:
    """One input of one command, as the manifest describes it."""

    name: str
    type: str
    positional: bool
    flag: str | None
    required: bool
    default: Any
    choices: list[str] | None
    help: str | None
    variadic: bool
    secret: bool
    env: str | None

    @property
    def repeats(self) -> bool:
        """Whether the value can be given more than once."""
        return self.variadic or self.type.startswith("list[")

    @property
    def client_required(self) -> bool:
        """Whether a generated client must supply the input instead of its inherited environment."""
        return self.required and self.env is None


@dataclass(frozen=True)
class Command:
    """One leaf command: a path of words and what it takes."""

    path: tuple[str, ...]
    summary: str
    description: str
    returns: str | None
    qualnames: tuple[str, ...]
    params: tuple[Param, ...]
    mcp: bool | None
    builtin: bool

    @property
    def method_name(self) -> str:
        """The client method for this command: `invoice-list` -> `invoice_list`."""
        return "_".join(part.replace("-", "_").replace(".", "_") for part in self.path)

    @property
    def class_name(self) -> str:
        """`invoice-list` -> `InvoiceList`."""
        return "".join(word.capitalize() for word in re.split(r"[-_. ]+", "_".join(self.path)) if word)


def _param(raw: dict[str, Any]) -> Param:
    typ, _ = split_type(raw.get("type") or "str")
    return Param(
        name=raw["name"],
        type=typ,
        positional=bool(raw.get("positional")),
        flag=raw.get("flag"),
        required=bool(raw.get("required")),
        default=raw.get("default"),
        choices=raw.get("choices") or literal_values(typ),
        help=raw.get("help"),
        variadic=bool(raw.get("variadic")),
        secret=bool(raw.get("secret")),
        env=raw.get("env"),
    )


def commands(document: dict[str, Any]) -> list[Command]:
    """Every leaf command of a current-version document, in declaration order, depth first.

    A node is a leaf when it declares a `command` body. A group is a node with
    `commands` or `apps` and no body, so it is walked through rather than emitted.
    """
    ir_version(document)
    found: list[Command] = []

    def walk(node: dict[str, Any], prefix: tuple[str, ...], *, root: bool = False) -> None:
        # The root node's `name` is the *app's* name (`shop`), not a word a user
        # types. `shop invoice list` fails with "unknown command 'shop'"; the
        # command line is `invoice list`. So the root contributes no path segment.
        name = node.get("name") or ""
        here = prefix if root else prefix + (name,)
        inner = node.get("command")
        if inner is not None:
            body = inner
            returns = body.get("returns") or {}
            params = tuple(_param(parameter) for parameter in body.get("params") or [])
            found.append(
                Command(
                    path=here,
                    summary=(body.get("summary") or "").strip(),
                    description=(body.get("description") or "").strip(),
                    returns=returns.get("type"),
                    qualnames=tuple(returns.get("qualnames") or ()),
                    params=params,
                    mcp=body.get("mcp"),
                    builtin=bool(body.get("builtin")),
                )
            )
        for child in list(node.get("commands") or []) + list(node.get("apps") or []):
            walk(child, here)

    walk(document, (), root=True)
    return found


def app_name(document: dict[str, Any]) -> str:
    """The app's name, as its root node declares it."""
    return document.get("name") or "app"
