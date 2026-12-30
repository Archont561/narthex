"""``narthex new``: the files of a new CLI tool."""

from __future__ import annotations

from typing import Annotated, Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Argument, Option
from narthex.core.errors import Conflict
from narthex.runtime.context import AppContext, Plan
from narthex_tools.cli.contracts.ports import ScaffoldPort
from narthex_tools.cli.services.scaffold import get_scaffold

group: CommandGroup[Any] = CommandGroup("new")


@group.cmd("new")
def handle_new(
    ctx: AppContext[Any],
    plan: Plan,
    name: Annotated[str, Argument()],
    scaffold: ScaffoldPort = Depends(get_scaffold),
    *,
    directory: str | None = Option(None, help="Where to write the project; ./<name> by default"),
    package: str | None = Option(None, help="The import package; the name with dashes as underscores by default"),
    force: bool = Option(False, help="Overwrite files that already exist"),
) -> dict[str, Any]:
    """Write the files of a new CLI tool: an app that runs, and its first command.

    NAME becomes the command, the package and the project directory. The
    result runs as ``<name>`` or ``python -m <package>`` and needs nothing
    beyond narthex.
    """
    tool = scaffold.plan(name, directory=directory, package=package, cwd=ctx.cwd)
    existing = tool.existing
    if existing and not force:
        raise Conflict(f"{tool.root / existing[0]} already exists", hint="pass --force to overwrite it")
    written_count = 0
    with plan:

        def write() -> None:
            nonlocal written_count
            written_count = len(scaffold.write(tool.with_force(force)))

        plan.step(f"write {len(tool.files)} file(s) under {tool.root}", write)
    if not ctx.dry:
        ctx.console.print(f"wrote {written_count} files under {tool.root}")
        ctx.console.print(f"  cd {tool.directory} && pip install -e .")
        ctx.console.print(f"  {tool.name} hello --name Ada")
    return {"name": tool.name, "package": tool.package, "directory": str(tool.root), "files": sorted(tool.files)}
