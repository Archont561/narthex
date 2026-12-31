"""``Field``: the one declaration of an input's initial value, prompt, help, secrecy, conversion and rule.

In a command signature the call sits in the default position::

    def close(ctx: Ctx, month: str = Field(prompt="Month to close"), *, force: bool = Field(False)) -> None: ...

``Field()`` with no initial value marks a required option. In a settings model
class the same declaration is a ``dataclasses`` field, so the model is a plain
dataclass::

    @dataclass
    class SettingsModel:
        api_key: str = Field(default="", secret=True)
"""

from __future__ import annotations

import dataclasses
import inspect
from typing import TYPE_CHECKING, Annotated, Any, cast, get_args, get_origin

from ..reflect import instance_of

if TYPE_CHECKING:
    from collections.abc import Callable


class _Unset:
    """The type of ``UNSET``: the input has no initial value."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "UNSET"

    def __bool__(self) -> bool:
        return False


#: What ``Field()`` without an initial value carries.
UNSET = _Unset()


class Declared:
    """Which of the three declaration classes marked an input."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"{self.name}(...)"


class _DeclarationField(dataclasses.Field[Any]):
    """A public declaration that also participates in ``dataclasses`` field handling.

    Keeping these markers as ``dataclasses.Field`` subclasses preserves their
    use as handler defaults, ``Annotated`` metadata and settings-model fields.
    """

    __slots__ = ()

    def __init__(
        self,
        default: Any,
        *,
        declared: str,
        env: str | None,
        include_env: bool,
        prompt: str | None,
        help: str | None,
        secret: bool,
        convert: Callable[[str], Any] | None,
        validate: Callable[[Any], Any] | None,
        default_factory: Callable[..., Any] | None,
        complete: Callable[..., Any] | None,
    ) -> None:
        metadata: dict[str, Any] = {"declared": Declared(declared)}
        if include_env:
            metadata["env"] = env
        metadata.update(
            {
                "prompt": prompt,
                "help": help,
                "secret": secret,
                "convert": convert,
                "validate": validate,
                "complete": complete,
            }
        )
        field_default: Any = default if default_factory is None else dataclasses.MISSING
        factory: Any = default_factory if default_factory is not None else dataclasses.MISSING
        kw_only: Any = dataclasses.MISSING
        args: tuple[Any, ...] = (field_default, factory, True, True, None, True, metadata, kw_only)
        # Python 3.14 added the optional field documentation argument to Field.
        if "doc" in inspect.signature(dataclasses.Field.__init__).parameters:
            args += (None,)
        super().__init__(*args)


if TYPE_CHECKING:
    # These are runtime declaration markers, like the former factories whose
    # calls returned Any, so they must not conflict with handler value types.
    Field: Any
    Option: Any
    Argument: Any
else:

    class Field(_DeclarationField):
        """Declare a settings field -- and, in a handler, either kind of input.

        This is the name a settings model uses. A handler picks a side: ``Option``
        for a value typed after its flag, ``Argument`` for one typed by position.
        ``Field`` still works in a handler, and the linter names it so a new one does
        not have to guess.

        ``default`` is the initial value; without it the input is required.
        ``prompt`` is the label the engine shows when the value is missing on a
        terminal, ``help`` the text in ``--help``, ``secret`` hides the value while
        it is typed and masks it in ``config`` output.
        ``convert`` turns one raw value (a token, a typed line, a JSON string) into
        the value, in place of the conversion the annotation implies; ``validate``
        checks the final value. Either raises ``ValueError`` to refuse what it is
        given, which becomes a usage error.
        A positional input has no default to put ``Field(...)`` in, so it declares
        itself in its annotation: ``month: Annotated[str, Field(prompt="Month")]``.
        ``default_factory`` provides the initial value when the input is not given.
        In a command it is resolved as a dependency is, so it may take the context;
        in a settings model it is a plain ``dataclasses`` factory.
        ``complete`` offers the values a shell completes this input to: it takes
        the prefix being typed and returns values or ``(value, description)``
        pairs, and may take the context as its first argument. It is called only
        while a line is being completed, and never for a settings field.
        """

        __slots__ = ()

        def __init__(
            self,
            default: Any = UNSET,
            *,
            prompt: str | None = None,
            help: str | None = None,
            secret: bool = False,
            convert: Callable[[str], Any] | None = None,
            validate: Callable[[Any], Any] | None = None,
            default_factory: Callable[..., Any] | None = None,
            complete: Callable[..., Any] | None = None,
        ) -> None:
            super().__init__(
                default,
                declared="Field",
                env=None,
                include_env=False,
                prompt=prompt,
                help=help,
                secret=secret,
                convert=convert,
                validate=validate,
                default_factory=default_factory,
                complete=complete,
            )

    class Option(_DeclarationField):
        """Declare an option: a value typed after its ``--name``.

        The keywords are the ones ``Field`` takes. Written for a parameter that
        would be positional -- no default, not keyword-only, not a ``bool`` -- it is
        refused when the command is declared, naming ``Argument`` instead.
        """

        __slots__ = ()

        def __init__(
            self,
            default: Any = UNSET,
            *,
            env: str | None = None,
            prompt: str | None = None,
            help: str | None = None,
            secret: bool = False,
            convert: Callable[[str], Any] | None = None,
            validate: Callable[[Any], Any] | None = None,
            default_factory: Callable[..., Any] | None = None,
            complete: Callable[..., Any] | None = None,
        ) -> None:
            super().__init__(
                default,
                declared="Option",
                env=env,
                include_env=True,
                prompt=prompt,
                help=help,
                secret=secret,
                convert=convert,
                validate=validate,
                default_factory=default_factory,
                complete=complete,
            )

    class Argument(_DeclarationField):
        """Declare an argument: a value typed by position.

        The keywords are the ones ``Field`` takes, and ``prompt`` matters most
        here: a positional has no flag to be found under, so a missing value is
        asked for by its prompt. Written for a parameter that would be an option,
        it is refused when the command is declared, naming ``Option`` instead.
        """

        __slots__ = ()

        def __init__(
            self,
            default: Any = UNSET,
            *,
            env: str | None = None,
            prompt: str | None = None,
            help: str | None = None,
            secret: bool = False,
            convert: Callable[[str], Any] | None = None,
            validate: Callable[[Any], Any] | None = None,
            default_factory: Callable[..., Any] | None = None,
            complete: Callable[..., Any] | None = None,
        ) -> None:
            super().__init__(
                default,
                declared="Argument",
                env=env,
                include_env=True,
                prompt=prompt,
                help=help,
                secret=secret,
                convert=convert,
                validate=validate,
                default_factory=default_factory,
                complete=complete,
            )


@dataclasses.dataclass(frozen=True)
class FieldInfo:
    """What a ``Field(...)``, ``Option(...)`` or ``Argument(...)`` marker declares, read back from its ``dataclasses.Field`` metadata."""

    declared: Declared
    env: str | None
    default: Any
    default_factory: Callable[..., Any] | None
    prompt: str | None
    help: str | None
    secret: bool
    convert: Callable[[str], Any] | None
    validate: Callable[[Any], Any] | None
    complete: Callable[..., Any] | None


def field_info(default: Any) -> FieldInfo | None:
    """The ``FieldInfo`` a parameter default carries, or ``None`` when it is a plain value."""
    if not instance_of(default, dataclasses.Field):
        return None
    f = cast("dataclasses.Field[Any]", default)
    meta = f.metadata
    factory = f.default_factory
    marked = meta.get("declared")
    declared: Declared = marked if isinstance(marked, Declared) else Declared("Field")
    return FieldInfo(
        declared=declared,
        env=_meta_str(meta, "env"),
        default=f.default,
        default_factory=factory if factory is not dataclasses.MISSING else None,
        prompt=_meta_str(meta, "prompt"),
        help=_meta_str(meta, "help"),
        secret=bool(meta.get("secret", False)),
        convert=_meta_callable(meta, "convert"),
        validate=_meta_callable(meta, "validate"),
        complete=_meta_callable(meta, "complete"),
    )


def annotated_field(ann: Any) -> FieldInfo | None:
    """The ``FieldInfo`` an ``Annotated[..., Field(...)]`` annotation carries, or ``None``.

    A positional input declares its prompt, help, secrecy, conversion, rule
    and values this way: it has no default to put ``Field(...)`` in.
    """
    if get_origin(ann) is not Annotated:
        return None
    for meta in get_args(ann)[1:]:
        info = field_info(meta)
        if info is not None:
            return info
    return None


def _meta_str(meta: Any, key: str) -> str | None:
    value = meta.get(key)
    return value if isinstance(value, str) else None


def _meta_callable(meta: Any, key: str) -> Callable[..., Any] | None:
    value = meta.get(key)
    return value if callable(value) else None
