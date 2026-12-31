"""Settings: one model, layered from defaults, files, the environment and ``--set``.

``Settings(Model, global_path=..., file_format="toml")`` is the settings
service of an app: it makes the merged model available as ``ctx.settings`` and
mounts the built-in ``<app> config`` command group, whose commands take the
service as ``Depends(get_settings)``.

Layers, low to high: the model's defaults, the global file, the local file, the
environment (``MYAPP_<KEY>``) and ``--set key=value``. The local file is the
first of ``<app>.<ext>``, ``.<app>.<ext>`` and ``.<app>/config.<ext>`` found
walking up from the working directory to the project root (a directory with
``.git`` or ``pyproject.toml``); two candidates in one directory are an error.

The ``config`` command group the service mounts is ``narthex.settings.commands``.
"""

from __future__ import annotations

import dataclasses
import importlib
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Generic, Literal, TypeVar, cast

from ..core.codecs import codec
from ..core.conversion import convert, converter, kind_of
from ..core.declarations.base import Shape
from ..core.declarations.field import UNSET
from ..core.declarations.setting import Setting
from ..core.errors import NarthexError, UsageError
from ..core.ports import Context  # noqa: TC001  # get_settings is a reflected dependency
from ..core.problems import Problem
from ..core.reflect import base, choices_of, hints_of, instance_of, is_sequence, item_type, type_name
from ..core.vocabulary import env_prefix

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from ..core.declarations.group import CommandGroup

T = TypeVar("T")

__all__ = ["MASK", "Scope", "Settings", "get_settings"]
MASK = "********"
SUPPORTED = "a type a conversion is registered for, or a list of one"
Scope = Literal["local", "global"]


def _yaml(attribute: str) -> Any:
    try:
        module = importlib.import_module("yaml")
    except ImportError:
        raise NarthexError("YAML config files need PyYAML") from None
    return getattr(module, attribute)


def _toml(value: Any) -> str:
    """One value as a config file writes it: a list item by item, anything else as its config-file codec says."""
    if instance_of(value, (list, tuple)):
        return "[" + ", ".join(_toml(item) for item in cast("Sequence[Any]", value)) + "]"
    form = codec.toml_of(value)
    if form is None:
        raise NarthexError(f"cannot write {type(value).__name__} to a config file")
    return form


def _supported(b: Any) -> bool:
    """True when the layers can carry a value of this type: a type a conversion is registered for, or a list of one."""
    if is_sequence(b):
        return converter.conversion_for(item_type(b)) is not None
    return converter.conversion_for(b) is not None


def _walk_up(cwd: Path) -> list[Path]:
    """The working directory and its ancestors up to the project root; only the working directory when there is none."""
    directory = cwd.resolve()
    out = [directory]
    while not ((directory / ".git").exists() or (directory / "pyproject.toml").is_file()):
        parent = directory.parent
        if parent == directory:
            return out[:1]
        directory = parent
        out.append(directory)
    return out


class Settings(Shape, Generic[T]):
    """The settings model and how it is loaded."""

    kind: ClassVar[str] = "settings"

    def __init__(self, model: type[T], *, global_path: str | Path | None = None, file_format: str = "toml") -> None:
        self.model = model
        self.name = getattr(model, "__name__", str(model))
        self.global_path = Path(global_path).expanduser() if global_path is not None else None
        self.file_format = file_format
        self._declarations: tuple[Setting, ...] | None = None

    @property
    def suffix(self) -> str:
        """The suffix of the settings files: ``toml`` or ``yaml``."""
        return "yaml" if self.file_format in ("yaml", "yml") else "toml"

    def declarations(self) -> tuple[Setting, ...]:
        """The settings the model declares, in the order the model declares them."""
        if self._declarations is None:
            model = cast("type[Any]", self.model)
            hints = hints_of(model) or {}
            out: list[Setting] = []
            for f in dataclasses.fields(model):
                default = f.default if f.default is not dataclasses.MISSING else UNSET
                factory = f.default_factory if f.default_factory is not dataclasses.MISSING else None
                help_text = f.metadata.get("help")
                out.append(
                    Setting(
                        model=self.name,
                        name=f.name,
                        type=hints.get(f.name, f.type),
                        default=default,
                        default_factory=factory,
                        secret=bool(f.metadata.get("secret", False)),
                        help=help_text if isinstance(help_text, str) else None,
                    )
                )
            self._declarations = tuple(out)
        return self._declarations

    def field(self, key: str) -> Setting:
        """One setting by name; an unknown name is a usage error."""
        declared = self.declarations()
        for f in declared:
            if f.name == key:
                return f
        raise UsageError(f"unknown setting {key!r}", hint="known settings: " + ", ".join(f.name for f in declared))

    def problems(self) -> list[Problem]:
        """What is wrong with the model and the format."""
        if not dataclasses.is_dataclass(self.model):
            return [Problem("settings: the model must be a dataclass")]
        problems: list[Problem] = []
        if self.file_format not in ("toml", "yaml", "yml"):
            problems.append(Problem(f"settings: file_format must be 'toml' or 'yaml', not {self.file_format!r}"))
        for field in dataclasses.fields(self.model):
            declared = field.metadata.get("declared")
            if declared is not None and getattr(declared, "name", "Field") != "Field":
                problems.append(
                    Problem(
                        f"settings: {self.name}.{field.name} is declared with {declared.name}(...), "
                        "which is for a handler input; a settings model uses Field(...)"
                    )
                )
        for f in self.declarations():
            if not _supported(base(f.type)):
                problems.append(Problem(f"settings: {f.model}.{f.name} has type {type_name(f.type)}; supported: {SUPPORTED}"))
        return problems

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The settings as IR JSON: the model, the file format and every setting it declares."""
        return {
            "kind": self.kind,
            "name": self.name,
            "format": self.file_format,
            "fields": [f.to_ir() for f in self.declarations()],
        }

    def discover(self, cwd: Path, *, app_name: str) -> Path | None:
        """The local config file for ``cwd``, or ``None``."""
        suffix = self.suffix
        for directory in _walk_up(cwd):
            found = [
                path
                for path in (
                    directory / f"{app_name}.{suffix}",
                    directory / f".{app_name}.{suffix}",
                    directory / f".{app_name}" / f"config.{suffix}",
                )
                if path.is_file()
            ]
            if len(found) > 1:
                raise NarthexError(f"two config files in {directory}: {found[0].name} and {found[1].name}")
            if found:
                return found[0]
        return None

    def read(self, path: Path) -> dict[str, Any]:
        """The settings in one config file."""
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise NarthexError(f"cannot read {path}: {exc}") from None
        if self.suffix == "toml":
            try:
                data: Any = tomllib.loads(text)
            except tomllib.TOMLDecodeError as exc:
                raise NarthexError(f"{path}: {exc}") from None
        else:
            data = _yaml("safe_load")(text)
        if data is None:
            return {}
        if not instance_of(data, dict):
            raise NarthexError(f"{path}: the top level must be a table of settings")
        return cast("dict[str, Any]", data)

    def write(self, path: Path, values: Mapping[str, Any]) -> None:
        """Write settings to a config file, creating its directory."""
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if self.suffix == "toml":
                text = "".join(f"{name} = {_toml(value)}\n" for name, value in values.items())
            else:
                text = cast("str", _yaml("safe_dump")(dict(values), sort_keys=False, default_flow_style=False, allow_unicode=True))
            path.write_text(text, encoding="utf-8")
        except OSError as exc:
            raise NarthexError(f"cannot write {path}: {exc}") from None

    def merge(self, *, app_name: str, env: Mapping[str, str], cwd: Path, overrides: Mapping[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
        """The merged values and, for each key, the layer it came from."""
        fields = {f.name: f for f in self.declarations()}
        known = "known settings: " + ", ".join(fields)
        values: dict[str, Any] = {}
        sources: dict[str, str] = {}
        for f in fields.values():
            if f.default_factory is not None:
                values[f.name] = f.default_factory()
                sources[f.name] = "default"
            elif f.default is not UNSET:
                values[f.name] = f.default
                sources[f.name] = "default"
        for layer, path in (("global", self.global_path), ("local", self.discover(cwd, app_name=app_name))):
            if path is None or not path.is_file():
                continue
            for key, raw in self.read(path).items():
                if key not in fields:
                    raise NarthexError(f"{path}: unknown setting {key!r}", hint=known)
                values[key] = self.from_file(fields[key], raw, path)
                sources[key] = layer
        prefix = env_prefix(app_name)
        for name, f in fields.items():
            variable = f"{prefix}_{name.upper()}"
            if env.get(variable):
                # Empty is unset here too: one rule for every variable, so that a
                # shell line that clears one does not set a setting to "".
                values[name] = self.from_text(f, env[variable], variable)
                sources[name] = "env"
        for key, raw in overrides.items():
            if key not in fields:
                raise UsageError(f"--set: unknown setting {key!r}", hint=known)
            values[key] = self.from_text(fields[key], raw, f"--set {key}")
            sources[key] = "override"
        missing = [name for name in fields if name not in values]
        if missing:
            first = missing[0]
            raise NarthexError(
                "missing required setting " + ", ".join(repr(name) for name in missing),
                hint=f"set it with --set {first}=..., {prefix}_{first.upper()} or '{app_name} config set {first}=...'",
            )
        return values, sources

    def load(self, *, app_name: str, env: Mapping[str, str], cwd: Path, overrides: Mapping[str, str]) -> T:
        """The merged settings model."""
        values, _ = self.merge(app_name=app_name, env=env, cwd=cwd, overrides=overrides)
        return self.model(**values)

    def from_file(self, f: Setting, raw: Any, path: Path) -> Any:
        """One value read from a config file; it must be of the kind the type arrives as.

        A choice and a sequence say what is wrong themselves; anything else is
        the conversion of the type, or of the items of a sequence.
        """
        b = base(f.type)

        def wrong() -> NarthexError:
            return NarthexError(f"{path}: setting {f.name!r} must be {type_name(f.type)}, not {type(raw).__name__}")

        if is_sequence(b):
            if not instance_of(raw, list):
                raise wrong()
            item = item_type(b)
            return [_from_file(item, entry, f, path, wrong, index) for index, entry in enumerate(cast("Sequence[Any]", raw))]
        choices = choices_of(b)
        if choices is not None:
            message = f"{path}: setting {f.name!r} must be one of {', '.join(str(choice) for choice in choices)}"
            # a boolean is not the number it equals: ``True`` is not the choice ``1``
            if not any(isinstance(raw, bool) == isinstance(choice, bool) and raw == choice for choice in choices):
                raise NarthexError(message)
            try:
                return b(raw) if isinstance(b, type) else raw
            except ValueError:
                raise NarthexError(message) from None
        return _from_file(b, raw, f, path, wrong)

    def from_text(self, f: Setting, raw: str, what: str) -> Any:
        """One value from the environment, ``--set`` or ``config set``: a string converted to the field's type."""
        b = base(f.type)
        if is_sequence(b):
            item = item_type(b)
            return [convert(item, part.strip(), what=what) for part in raw.split(",") if part.strip()]
        return convert(b, raw, what=what)

    def mask(self, f: Setting, value: Any, *, reveal: bool = False) -> Any:
        """The value as it may be shown: masked when the field is a secret."""
        return MASK if f.secret and not reveal else value

    def group(self) -> CommandGroup[Any]:
        """The built-in ``<app> config`` commands: the service's own command group."""
        from .service import command_group

        return command_group()


def _from_file(annotation: Any, raw: Any, f: Setting, path: Path, wrong: Callable[[], NarthexError], item: int | None = None) -> Any:
    """One value of a config file through the conversion of ``annotation``.

    The value must be of the kind the type arrives as, a string being the token
    of a choice, or ``wrong()`` says what a file cannot hold. ``item`` is the
    place of the value in a list. A value of the right kind that the conversion
    refuses is named by what the conversion said.
    """
    conversion = converter.conversion_for(annotation)
    if conversion is None:
        raise NarthexError(f"{path}: setting {f.name!r} has unsupported type {type_name(f.type)}")
    kind = kind_of(raw)
    arrives_as = kind is not None and (conversion.json == "enum" or kind == conversion.json or (conversion.json == "number" and kind == "integer"))
    must_be = f"{path}: setting {f.name!r} must be {type_name(f.type)}"
    if not arrives_as and item is None:
        raise wrong()
    if not arrives_as:
        raise NarthexError(f"{must_be}: item {item} is {type(raw).__name__}")
    try:
        return conversion.from_json(annotation, raw)
    except (ValueError, ArithmeticError) as exc:
        where = "" if item is None else f"item {item}: "
        raise NarthexError(f"{must_be}: {where}{exc}") from None


def get_settings(ctx: Context) -> Settings[Any]:
    """The settings service of the running app: what ``Depends(get_settings)`` provides."""
    settings: Settings[Any] | None = ctx.app.settings
    if settings is None:
        raise NarthexError("this app has no settings")
    return settings
