"""Serialization: what an app declares, as plain data.

Every shape writes its own IR (``to_ir``): this module is the document around
those parts, and the reading of one. The document is versioned: readers require
an ``ir`` key equal to ``IR_VERSION``.

* ``tree(root)`` is the document of a whole group: every group with the
  descriptors of the commands declared under it. A group that does not build is
  its name and its problems. What an app adds to its group (the services it
  mounts, the problems of its agent surface) is the app's own
  ``App.document()``.
* ``command(fn)`` is the descriptor of one command function, mounted or not.
* ``walk(document, path)`` yields every command descriptor with its path after
  checking the root version. It is a lightweight traversal, not a strict IR
  validator: unknown keys and malformed child shapes are outside its boundary.
  Strict document validation is available through ``validate_document`` and the
  native ``narthex-core`` reader; ``walk_unchecked`` shares the traversal for
  readers that own a different version boundary.
* ``version(document)`` requires the exact current IR version; missing, older,
  and unknown version markers are rejected without migration.
* ``validate_document(document)`` is the explicitly strict schema validator;
  it checks declaration shapes and unknown/missing keys without changing the
  lightweight walkers' contract.
* ``SerializedCommand(descriptor)`` (``narthex.core.declarations.serialized``)
  is a command read back from its descriptor, the shape a linter asks about a
  document it did not write. It is a projection for lint rules, not a strict
  document validator.

A descriptor is a plain mapping that ``json.dumps`` takes as it is. The
lightweight projections do not judge what it describes: that is the linter's job
(``narthex_tools.services.linter``). ``validate_document`` is the separate strict
shape check described above.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from . import schemas
from .declarations.base import IR_VERSION
from .declarations.command import Command
from .errors import NarthexError, StartupError
from .ir_schema import validate_document as _validate_document
from .reflect import is_context, is_plan
from .tree import build

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence
    from pathlib import Path

    from .declarations.group import CommandGroup
    from .problems import Problem


def unbuildable(root: CommandGroup[Any], problems: Sequence[Problem], *, base: Path | None = None) -> dict[str, Any]:
    """The document of a group that does not build: what it is called and every problem; there is no tree."""
    return {
        "ir": IR_VERSION,
        "kind": root.kind,
        "name": root.name,
        "problems": [problem.to_ir(base=base) for problem in problems],
    }


def tree(root: CommandGroup[Any], *, base: Path | None = None, source: bool = False, strict: bool = False) -> dict[str, Any]:
    """The whole group as data: every group with the descriptors of the commands declared under it.

    A group that does not build is described by its name and its ``problems``,
    the declaration problems the tree reports. ``base`` makes file names
    relative to that directory; ``source`` adds the source of each function,
    which the linter parses.
    """
    try:
        build(root)
    except StartupError as exc:
        return unbuildable(root, exc.problems, base=base)
    document = {"ir": IR_VERSION, **root.to_ir(base=base, source=source)}
    return with_defs(document, strict=strict)


def with_defs(document: dict[str, Any], *, strict: bool = False) -> dict[str, Any]:
    """``document`` with its ``$defs`` table: what every return in it names, and what could not be described.

    ``$defs`` is root-level and shared, because two commands returning
    ``Invoice`` name one definition, not two. It is added here rather than in a
    group's ``to_ir`` because a group mounted under another would then carry its
    own table, and a reader would have to merge them.

    A return that cannot be described leaves the table out of that return's
    models and names the reason in ``problems``; the rest of the document is
    still written. ``$defs`` is absent, not empty, when nothing needed it -- an
    app whose commands return ``str`` has no table; a manifest without named
    models does not need a ``$defs`` table.
    """
    defs, problems = schemas.collect(document, strict=strict)
    if defs:
        document["$defs"] = defs
    if problems:
        document["problems"] = [*document.get("problems", ()), *(problem.to_ir() for problem in problems)]
    return document


def command(
    fn: Callable[..., Any],
    *,
    name: str | None = None,
    mcp: bool | None = None,
    builtin: bool = False,
    is_ctx: Callable[[Any], bool] = is_context,
    is_plan: Callable[[Any], bool] = is_plan,
    base: Path | None = None,
    source: bool = True,
) -> dict[str, Any]:
    """The descriptor of one command function, whether or not it is mounted.

    The function is reflected the way ``@app.cmd`` reflects it. One that cannot
    be declared has no inputs: its ``problems`` say why.
    """
    return Command(fn, name=name, mcp=mcp, builtin=builtin, is_ctx=is_ctx, is_plan=is_plan).to_ir(base=base, source=source)


def validate_document(document: Any) -> None:
    """Validate the complete IR v1 shape, or raise ``NarthexError``.

    This is the strict Python schema validator.  The lightweight walkers below
    deliberately keep their version-only boundary.
    """
    _validate_document(document)


def walk(document: Mapping[str, Any], path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Mapping[str, Any]]]:
    """Walk commands after checking only the root version, parents before children.

    This deliberately does not reject unknown keys or validate child shapes.
    Use ``validate_document`` or the native IR reader when strict validation is
    required.
    """
    version(document)
    yield from walk_unchecked(document, path)


def walk_unchecked(document: Mapping[str, Any], path: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Mapping[str, Any]]]:
    """Walk an IR-shaped mapping without requiring its root version marker."""
    own = document.get("command")
    if own is not None:
        yield path, own
    for child in (*document.get("commands", ()), *document.get("apps", ())):
        yield from walk_unchecked(child, (*path, str(child["name"])))


def version(document: Mapping[str, Any]) -> int:
    """Require the exact IR version this package reads; a missing marker is not inferred."""
    if "ir" not in document:
        raise NarthexError(f"missing IR version; expected {IR_VERSION}")
    found = document["ir"]
    if isinstance(found, bool) or not isinstance(found, int) or found != IR_VERSION:
        raise NarthexError(f"unsupported IR version {found!r}; this narthex reads {IR_VERSION}")
    return found
