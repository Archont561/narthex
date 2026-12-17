"""The built-in ``<app> config`` command group: ``path``, ``list``, ``get``, ``set`` and ``init``.

Every command is an ordinary one: it takes the context, the settings service
(``get_settings``) as a ``Depends``, and its inputs
as ``Field`` defaults. Nothing here is ever exposed to agents.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..core.declarations.depends import Depends
from ..core.declarations.field import Field
from ..core.declarations.group import CommandGroup
from ..core.errors import Conflict, UsageError
from ..core.ports import Context
from . import Scope, Settings, get_settings

if TYPE_CHECKING:
    from pathlib import Path

CONFIG_HELP = "Read and write the settings files."


def _target(settings: Settings[Any], cwd: Path, app_name: str, scope: str) -> Path:
    if scope == "global":
        if settings.global_path is None:
            raise UsageError("this app has no global config file", hint="pass --scope local")
        return settings.global_path
    return settings.discover(cwd, app_name=app_name) or cwd / f"{app_name}.{settings.suffix}"


def config_group() -> CommandGroup[Any]:
    """The commands of ``<app> config``. The root app mounts the group when it has settings."""
    group: CommandGroup[Any] = CommandGroup("config", help=CONFIG_HELP, mcp=False, builtin=True)

    @group.cmd("path")
    def show_path(ctx: Context, settings: Settings[Any] = Depends(get_settings)) -> dict[str, Any]:
        """Show which config files are in use."""
        local = settings.discover(ctx.cwd, app_name=ctx.app.name)
        return {
            "format": settings.file_format,
            "global": str(settings.global_path) if settings.global_path is not None else None,
            "local": str(local) if local is not None else None,
        }

    @group.cmd("list")
    def list_settings(
        ctx: Context,
        settings: Settings[Any] = Depends(get_settings),
        *,
        reveal: bool = Field(False, help="Show secret values"),
    ) -> list[dict[str, Any]]:
        """List every setting with its value and where it comes from."""
        values, sources = settings.merge(app_name=ctx.app.name, env=ctx.env, cwd=ctx.cwd, overrides=ctx.overrides)
        return [{"key": f.name, "value": settings.mask(f, values[f.name], reveal=reveal), "source": sources[f.name]} for f in settings.declarations()]

    @group.cmd("get")
    def get_setting(
        ctx: Context,
        key: str,
        settings: Settings[Any] = Depends(get_settings),
        *,
        reveal: bool = Field(False, help="Show a secret value"),
    ) -> Any:
        """Print one setting."""
        f = settings.field(key)
        values, _ = settings.merge(app_name=ctx.app.name, env=ctx.env, cwd=ctx.cwd, overrides=ctx.overrides)
        return settings.mask(f, values[key], reveal=reveal)

    @group.cmd("set")
    def set_setting(
        ctx: Context,
        assignment: str,
        settings: Settings[Any] = Depends(get_settings),
        *,
        scope: Scope = Field("local", help="Which file to write"),
    ) -> dict[str, Any]:
        """Set one setting in a config file."""
        key, sep, raw = assignment.partition("=")
        if not sep or not key:
            raise UsageError(f"expected KEY=VALUE, not {assignment!r}")
        f = settings.field(key)
        target = _target(settings, ctx.cwd, ctx.app.name, scope)
        data = settings.read(target) if target.is_file() else {}
        data[key] = settings.from_text(f, raw, key)
        with ctx.dry_run() as plan:

            @plan.step("set {key} in {path}")
            def write(key: str, path: str) -> None:
                settings.write(target, {f.name: data[f.name] for f in settings.declarations() if f.name in data})

            write(key, str(target))
        return {"key": key, "value": settings.mask(f, data[key]), "file": str(target)}

    @group.cmd("init")
    def init_file(
        ctx: Context,
        settings: Settings[Any] = Depends(get_settings),
        *,
        scope: Scope = Field("local", help="Which file to create"),
        force: bool = Field(False, help="Overwrite an existing file"),
    ) -> dict[str, Any]:
        """Write a config file with the current values; secrets are left empty."""
        target = _target(settings, ctx.cwd, ctx.app.name, scope)
        if target.exists() and not force:
            raise Conflict(f"{target} already exists", hint="pass --force to overwrite it")
        values, _ = settings.merge(app_name=ctx.app.name, env=ctx.env, cwd=ctx.cwd, overrides=ctx.overrides)
        with ctx.dry_run() as plan:

            @plan.step("write {path}")
            def write(path: str) -> None:
                settings.write(
                    target,
                    {f.name: ("" if f.secret and isinstance(values[f.name], str) else values[f.name]) for f in settings.declarations()},
                )

            write(str(target))
        return {"file": str(target), "settings": len(values)}

    return group
