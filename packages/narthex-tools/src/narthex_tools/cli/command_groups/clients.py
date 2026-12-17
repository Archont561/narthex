"""``narthex clients``: a typed client for an app, generated from its manifest."""

from __future__ import annotations

from typing import Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Option
from narthex.core.errors import Conflict
from narthex.runtime.context import AppContext
from narthex_tools.cli import clientgen as generator
from narthex_tools.cli.contracts.ports import ToolchainPort
from narthex_tools.cli.services.load import read_project
from narthex_tools.cli.services.toolchain import PATH_HELP, TARGET_HELP, get_toolchain

group: CommandGroup[Any] = CommandGroup("clients")


@group.cmd("clients")
def handle_clients(
    ctx: AppContext[Any],
    toolchain: ToolchainPort = Depends(get_toolchain),
    *,
    lang: str = Option("python", help="Target language: python, typescript or rust"),
    out: str = Option(".", help="Directory to write the client into"),
    target: str = Option(".", help=TARGET_HELP),
    path: str = Option(".", help=PATH_HELP),
    force: bool = Option(False, help="Replace a file that is already there"),
) -> None:
    """Write a typed client for an app: one file, no runtime dependency on narthex.

    The client builds a command line and decodes the app's ``--json`` output,
    because the command line is the interface. Its methods carry the types of
    their inputs and of what the command returns, taken from the manifest's
    ``$defs`` -- so ``show`` is ``Promise<Invoice>``, not ``Promise<unknown>``.

    A file that is already there is left alone unless ``--force`` is given.
    """
    if lang not in generator.EMITTERS:
        raise Conflict(
            f"unknown target language {lang!r}",
            hint=f"choose one of {', '.join(sorted(generator.EMITTERS))}",
        )
    project = read_project(ctx.cwd / path)
    if project is not None and not project.codegen:
        raise Conflict("client code generation is disabled in pyproject.toml", hint="set codegen = true under [tool.narthex] to enable it")
    document = toolchain.document(target, path=ctx.cwd / path)
    written = generator.generate(document, lang, defs=document.get("$defs"))
    destination = ctx.cwd / out / written.filename
    if destination.exists() and not force:
        raise Conflict(
            f"{destination} is already there",
            hint="pass --force to replace it, or --out to write somewhere else",
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(written.text, encoding="utf-8")
    ctx.console.print(f"wrote {destination}")
