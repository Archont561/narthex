"""``narthex add``: one command module in a project that already exists."""

from __future__ import annotations

from typing import Annotated, Any

from narthex import CommandGroup
from narthex.core.declarations.depends import Depends
from narthex.core.declarations.field import Argument, Option
from narthex.core.errors import Conflict
from narthex.runtime.context import AppContext
from narthex_tools.cli.contracts.ports import ScaffoldPort
from narthex_tools.cli.services.scaffold import get_scaffold

group: CommandGroup[Any] = CommandGroup("add")


@group.cmd("add")
def handle_add(
    ctx: AppContext[Any],
    path: Annotated[str, Argument(help="The command to add, as the words that type it: users/search")],
    scaffold: ScaffoldPort = Depends(get_scaffold),
    *,
    package: str | None = Option(None, help="The import package; the one directory under src/ by default"),
    force: bool = Option(False, help="Overwrite the module if it is already there"),
) -> None:
    """Add a command module to a project: the file, with the function its decorator will name.

    The file holds the function and nothing else. Registering it on the app is a
    change to a module this command did not write, so it is left to you -- the
    module is written where the registration will find it.
    """
    import_name = package or _package_under(ctx.cwd)
    plan = scaffold.plan_command(path, root=ctx.cwd, package=import_name)
    if plan.exists and not force:
        raise Conflict(f"{plan.root / plan.relative} already exists", hint="pass --force to overwrite it")
    with ctx.dry_run() as plan_steps:

        @plan_steps.step("write {relative}")
        def write(relative: str) -> None:
            scaffold.write_command(plan)

        write(str(plan.relative))
    if not ctx.dry:
        ctx.console.print(f"wrote {plan.root / plan.relative}")


def _package_under(root: object) -> str:
    """The import package of the project at ``root``: the one directory under ``src``.

    A project with no ``src`` is refused rather than guessed at, because
    ``narthex add`` writing into a layout it invented would be worse than saying
    it does not know where to put the file.
    """
    from pathlib import Path

    from narthex.core.errors import NotFound

    here = Path(str(root)) / "src"
    packages = [item.name for item in here.iterdir() if item.is_dir() and (item / "__init__.py").exists()] if here.is_dir() else []
    if len(packages) != 1:
        raise NotFound(
            f"no single package under {here}",
            hint="pass --package to name the import package",
        )
    return packages[0]
