"""``narthex manifest``: the IR of an app as one file, or the check that the file still matches."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup, __version__
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex.core.errors import Conflict, UsageError
from narthex_tools.context import AppContext
from narthex_tools.contracts.ports import OpencliPort, ToolchainPort
from narthex_tools.providers import get_opencli_service, get_toolchain_service
from narthex_tools.settings import PATH_HELP, TARGET_HELP

group: CommandGroup[Any] = CommandGroup("manifest")

#: The formats ``--format`` accepts. The first is the IR itself; the others are
#: projections of it, and each one says so in the document it writes.
FORMATS = ("narthex", "opencli")


@group.cmd("manifest", mcp=False)
def handle_manifest(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain_service),
    opencli: OpencliPort = Depends(get_opencli_service),
    *,
    check: bool = Option(False, help="Compare the file with the code instead of writing the manifest"),
    format: str = Option("narthex", help="The document to write: the narthex IR, or an OpenCLI description (opencli.org)"),
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    strict: bool = Option(False, help="Refuse a return type that is not a dataclass, TypedDict, NamedTuple, Enum or pydantic model"),
) -> str | None:
    """The IR of an app as one file: every command, input, hook and renderer, in the order the IR builds it.

    ``narthex manifest > narthex.json`` writes the file that
    ``narthex check`` compares against the code. ``--check`` compares instead of
    writing: the manifest is stale when it differs from what the code builds,
    which is an error, not a warning (rule C001).

    ``--format opencli`` writes a projection instead: the OpenCLI Specification
    document of the same app, for a reader that has never heard of narthex. It
    is lossy by decision (decision-22), and the drift check has no opinion about
    it -- ``--check`` compares the narthex manifest only.
    """
    if format not in FORMATS:
        raise UsageError(f"unknown format {format!r}", hint=f"the formats are {', '.join(FORMATS)}")
    if check and format != "narthex":
        raise UsageError(
            "--check compares the narthex manifest only", hint="drop --format to check the manifest, or drop --check to write an OpenCLI document"
        )
    if check:
        stale = toolchain.drift(target, path=ctx.cwd / path)
        if stale is not None:
            raise Conflict(f"the manifest is stale: {stale}", hint="run narthex manifest to write it")
        return None
    if format == "opencli":
        ir = toolchain.document(target, path=ctx.cwd / path, strict=strict)
        return opencli.write(opencli.document(ir, version=__version__))
    return toolchain.manifest(target, path=ctx.cwd / path, strict=strict)
