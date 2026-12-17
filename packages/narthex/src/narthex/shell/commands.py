"""The built-in ``<app> shell`` command group: an interactive session, and ``completion``, ``completions``, ``install`` and ``uninstall``.

Every command is an ordinary one: it takes the context, the shell service and
the host as ``Depends``, and its inputs as ``Option`` or ``Argument`` defaults. What differs
between the shells is a method of ``ShellKind``,
so nothing here branches on one. Nothing here is ever exposed to agents.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any

from ..core.declarations.depends import Depends
from ..core.declarations.field import Argument, Option
from ..core.declarations.group import CommandGroup
from ..core.errors import Conflict, NarthexError, NotFound
from ..runtime.context import AppContext, get_host
from ..runtime.ports import Host
from .complete import readme
from .kinds import ShellKind
from .ports import ShellPort
from .service import get_shell

SHELL_HELP = "An interactive session, and the completion scripts for bash, zsh, fish and PowerShell."


def _completion_commands(group: CommandGroup[Any]) -> None:
    """The two commands that ship the completion scripts: one printed, all of them written."""

    @group.cmd
    def completion(
        ctx: AppContext[Any],
        shell: Annotated[ShellKind, Argument(convert=ShellKind.convert)],
        service: ShellPort = Depends(get_shell),
    ) -> str:
        """Print the completion script for a shell: bash, zsh, fish or powershell."""
        return service.script(shell, ctx.app.name, overrides=ctx.app.templates)

    @group.cmd
    def completions(
        ctx: AppContext[Any],
        directory: Annotated[str, Argument()],
        service: ShellPort = Depends(get_shell),
    ) -> dict[str, Any]:
        """Write every shell's completion script and a README to a directory.

        The README says where each shell loads its script from. ``shell
        install <shell>`` writes one script there; this is for shipping them.
        """
        target = ctx.cwd / directory
        home = Path(ctx.env["HOME"]) if ctx.env.get("HOME") else Path.home()
        name = ctx.app.name
        overrides = ctx.app.templates
        files = [(target / kind.filename(name), service.script(kind, name, overrides=overrides)) for kind in ShellKind]
        files.append((target / "README.md", readme(name, env=ctx.env, home=home, overrides=overrides)))
        with ctx.dry_run() as plan:

            @plan.step("write {path}")
            def write(path: Path, text: str) -> None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

            for path, text in files:
                write(path, text)
        return {"directory": str(target), "files": [str(path) for path, _ in files]}


def shell_group() -> CommandGroup[Any]:
    """The commands of ``<app> shell``: a session as the group's own command, then ``completion``, ``completions``, ``install`` and ``uninstall``."""
    group: CommandGroup[Any] = CommandGroup("shell", help=SHELL_HELP, mcp=False, builtin=True)

    @group.cmd("")
    async def repl(ctx: AppContext[Any], service: ShellPort = Depends(get_shell), host: Host = Depends(get_host)) -> None:
        """An interactive session, and the completion scripts for bash, zsh, fish and PowerShell.

        With no sub-command this starts a session: one command line per line,
        with the same parsing, prompts, hooks and output as on the command
        line. TAB completes from the command tree; ``exit``, ``quit`` or
        Ctrl-D leaves it; Ctrl-C drops the line being typed, or stops the
        command that is running. Piped lines run as a script, without a
        prompt.
        """
        streams = getattr(host, "streams", None)
        if streams is None:
            raise NarthexError("shell needs the CLI host")
        stdin, stdout, stderr = streams
        await service.session(
            ctx.app,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            interactive=host.interactive,
            env=ctx.env,
            cwd=ctx.cwd,
        )

    _completion_commands(group)

    @group.cmd
    def install(
        ctx: AppContext[Any],
        service: ShellPort = Depends(get_shell),
        *,
        shell: ShellKind = Option(
            default_factory=ShellKind.detect,
            convert=ShellKind.convert,
            help="bash, zsh, fish or powershell; $SHELL by default",
        ),
        path: str | None = Option(None, help="Where to write the script; the shell's own place by default"),
        force: bool = Option(False, help="Overwrite an existing file"),
    ) -> dict[str, Any]:
        """Write the completion script where the shell will find it."""
        target = service.target(shell, ctx.app.name, path, cwd=ctx.cwd, env=ctx.env)
        if target.exists() and not force:
            raise Conflict(f"{target} already exists", hint="pass --force to overwrite it")
        with ctx.dry_run() as plan:

            @plan.step("write {path}")
            def write(path: str) -> None:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(service.script(shell, ctx.app.name, overrides=ctx.app.templates), encoding="utf-8")

            write(str(target))
        if not ctx.dry:
            for line in shell.next_steps(target):
                ctx.console.print(line)
        return {"shell": shell.value, "path": str(target)}

    @group.cmd
    def uninstall(
        ctx: AppContext[Any],
        service: ShellPort = Depends(get_shell),
        *,
        shell: ShellKind = Option(
            default_factory=ShellKind.detect,
            convert=ShellKind.convert,
            help="bash, zsh, fish or powershell; $SHELL by default",
        ),
        path: str | None = Option(None, help="Where the script is; the shell's own place by default"),
    ) -> dict[str, Any]:
        """Remove the completion script."""
        target = service.target(shell, ctx.app.name, path, cwd=ctx.cwd, env=ctx.env)
        if not target.exists():
            raise NotFound(f"{target} does not exist")
        with ctx.dry_run() as plan:

            @plan.step("remove {path}")
            def remove(path: str) -> None:
                target.unlink()

            remove(str(target))
        return {"shell": shell.value, "path": str(target)}

    return group
