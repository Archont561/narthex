"""``Secret[T]``: a value that is read once, and redacted everywhere it could be printed.

A secret is written in the annotation of an input, and the framework marks the
input secret from the type, so nothing else has to say so::

    from narthex import Secret

    @app.cmd
    def deploy(token: Secret[str]) -> None:
        client = Client(token.expose())
        print(f"deploying with {token}")  # deploy with ********

Where a secret may come from: a token on the command line, the environment
variable an input names with ``env=``, or a prompt. All three are accepted, and
none of them is echoed -- the mask is what the framework writes everywhere, so a
secret typed at the prompt, given as ``--token`` or read from ``MYAPP_TOKEN`` is
indistinguishable in output, the IR and the failure report. What the framework
cannot unsay is the shell history and ``ps``, which is why ``narthex check``
reports a secret that has neither ``env=`` nor a prompt: it could only have been
typed. That finding is advice, not a refusal; an app that types a secret keeps
working.

The only read is ``Secret.expose``, which makes every use of the value
visible in review. Everywhere else it is ``********``: ``repr``, ``str``,
``format``, an f-string, a value compared in a test, the record a command
returns. A default that is a ``Secret`` is redacted in the IR and in help, so a
value baked into an annotation stays out of ``myapp ir`` and ``myapp <cmd>
--help``.

``Secret[str]`` is what an input is annotated with. The conversion of the type
is registered for ``Secret`` itself, which is what makes ``Secret[int]`` a port
number that is redacted the same way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, Generic, TypeVar, cast, get_args, get_origin

from .codecs import codec
from .conversion import converter
from .reflect import base

if TYPE_CHECKING:
    from collections.abc import Sequence

T = TypeVar("T")

#: What a secret is printed as, wherever it is not exposed.
MASK = "********"


class Secret(Generic[T]):
    """A value that is redacted wherever it is printed, and read only by ``expose``."""

    __slots__ = ("_value",)

    def __init__(self, value: T) -> None:
        self._value = value

    def expose(self) -> T:
        """The value itself. Every use of it is a line a reviewer can find."""
        return self._value

    def __repr__(self) -> str:
        return f"Secret({MASK})"

    def __str__(self) -> str:
        return MASK

    def __format__(self, spec: str) -> str:
        """An f-string shows the mask, whatever the format spec asks for."""
        return MASK

    def __eq__(self, other: object) -> bool:
        """Two secrets are equal when they hold the same value: a test may compare them without printing them."""
        if not isinstance(other, Secret):
            return NotImplemented
        theirs: Any = cast("Any", other)._value
        return bool(self._value == theirs)

    def __hash__(self) -> int:
        """Hashed by what it holds, so a secret may sit in a set or be a key of a mapping."""
        return hash((Secret, self._value))


def secret_of(ann: Any) -> Any | None:
    """The type a ``Secret`` annotation wraps: ``str`` for ``Secret[str]``, ``Secret`` for the bare name.

    ``None`` when ``ann`` is not a ``Secret`` annotation at all, which is the
    question the framework asks of every input.
    """
    if ann is Secret or (isinstance(ann, type) and issubclass(ann, Secret)):
        return Secret
    if get_origin(ann) is Secret:  # ``Secret[str]``: its origin is ``Secret`` itself, its argument what it wraps
        args = get_args(ann)
        return args[0] if args else Secret
    return None


def is_secret(ann: Any) -> bool:
    """True when the annotation is a ``Secret``: ``Secret[str]``, or ``Secret`` itself."""
    return secret_of(ann) is not None


def is_secret_field(ann: Any) -> bool:
    """True when an input's annotation is a ``Secret``, however it is spelled: bare, subscripted or ``Annotated``.

    This is the question the declaration asks of every input, so an input written
    ``Annotated[Secret[str], Field(...)]`` is secret too. The type is not
    stripped of its ``Secret``: the parameter arrives as a ``Secret`` and the
    handler reads it with ``expose()``.
    """
    if get_origin(ann) is Annotated:
        return any(is_secret_field(arg) for arg in get_args(ann)[1:])
    return secret_of(ann) is not None


def redacted(value: object) -> object:
    """What a JSON form of ``value`` may show: a secret becomes the mask, and so does every secret inside it."""
    if isinstance(value, Secret):
        return MASK
    if isinstance(value, dict):
        mapping = cast("dict[object, object]", value)
        return {key: redacted(item) for key, item in mapping.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        items = cast("Sequence[object]", list(cast("Sequence[object]", value)))
        return [redacted(item) for item in items]
    return value


@converter(Secret, first=True)
def secret_conversion(ann: Any, raw: str) -> Any:
    """A token as the secret of its type: the token converted to what the ``Secret`` wraps, then hidden.

    The annotation is passed because the conversion is registered for ``Secret``
    itself: ``Secret[int]`` arrives as the subscript, and its port is an ``int``.
    """
    inner = secret_of(ann)
    wrapped = str if inner is None or inner is Secret else inner
    conversion = converter.conversion_for(wrapped)
    value = raw if conversion is None else conversion(base(wrapped), raw)
    return Secret(value)


@codec(Secret)
def secret_text(value: Secret[Any]) -> str:
    """The text form of a secret is the mask: a record that holds one shows no more than ``str`` does."""
    return MASK


@codec.json(Secret)
def secret_json(value: Secret[Any]) -> Any:
    """The JSON form of a secret is the mask too, at any depth of a record, with no call to ``encode``."""
    return MASK


__all__ = [
    "MASK",
    "Secret",
    "is_secret",
    "is_secret_field",
    "redacted",
    "secret_conversion",
    "secret_json",
    "secret_of",
    "secret_text",
]
