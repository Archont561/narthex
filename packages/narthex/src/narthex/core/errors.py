"""Failures: the typed errors, the exit codes they map to, and the JSON body of one.

A handler raises; the engine picks the exit code and prints once, as text or,
under ``--json``, as one JSON object; ``narthex.output.failures`` is how it
prints. Nothing here writes to stdout: a failure is a diagnostic and belongs on
stderr.

Exit codes: 0 success and help, 2 usage, ``NarthexError.exit_code`` (1 unless a
subclass changes it), 1 for anything else, 130 for an interrupt, 141 when
stdout is closed early. A handler that raises ``SystemExit(code)`` ends with
that code and nothing is printed for it: it has already said what it wanted to
say, as a linter that lists its findings and exits 1 does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from .problems import Problem

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The exit statuses the engine itself answers with: success and help, a usage
#: error, an interrupt, and a closed pipe. A subclass of ``NarthexError``
#: may not take one of them, because then a caller could not tell its failure
#: from the framework's.
OWED_CODES = {0: "success and help", 2: "a usage error", 130: "an interrupt", 141: "a closed pipe"}

#: True while this module defines the framework's own classes, which are where OWED_CODES come from.
_defining_ourselves = True


class NarthexError(Exception):
    """Base class of the typed errors.

    ``exit_code`` is the CLI exit status; 0, 2, 130 and 141 belong to the engine,
    and a subclass that takes one of them is refused when it is declared.
    ``hint`` adds a ``hint`` node after the ``error`` node. ``render(ctx)`` may
    be overridden to take over the text of the ``error`` node; JSON output and
    MCP keep using ``message``.
    """

    kind = "internal"
    exit_code = 1

    def __init_subclass__(cls, **kwargs: object) -> None:
        """Refuse an error of an app that takes an exit status the engine answers with.

        The framework defines the statuses (``OWED_CODES``) and its own
        classes name them; the check is about what an app adds. It runs when
        the class is created, so a collision is an import-time mistake, seen
        while the app is being written rather than when a user hits that path.
        """
        super().__init_subclass__(**kwargs)
        named = "exit_code" in cls.__dict__
        taken = OWED_CODES.get(cls.exit_code)
        if named and taken is not None and not _defining_ourselves:
            raise TypeError(
                f"{cls.__name__}.exit_code is {cls.exit_code}, which is what the framework exits with for "
                f"{taken}; choose another code, or 1 for a failure the framework has no category for"
            )

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint

    def render(self, ctx: Any) -> str:
        """The text of the ``error`` node of the failure tree in text mode."""
        return str(self)


class UsageError(NarthexError):
    """Bad argv, a missing input or an invalid value: exit 2."""

    kind = "usage"
    exit_code = 2


class Refused(NarthexError):
    """A gate said no: exit 3."""

    kind = "refused"
    exit_code = 3


class NotFound(NarthexError):
    """Something the command needs does not exist: exit 4."""

    kind = "not_found"
    exit_code = 4


class Conflict(NarthexError):
    """The current state does not allow the operation: exit 5."""

    kind = "conflict"
    exit_code = 5


class OutputError(NarthexError):
    """A value could not be encoded or rendered, or a renderer misbehaved: a bug, exit 1."""


class StartupError(NarthexError):
    """The declarations do not build a valid command tree. Every problem is listed at once.

    ``errors`` is what the engine prints, one line per problem; ``problems``
    is the same list as ``Problem`` objects, with
    the path and the source location of each.
    """

    def __init__(self, errors: list[str], problems: list[Problem] | None = None) -> None:
        self.errors = errors
        self.problems = problems if problems is not None else [Problem(error) for error in errors]
        super().__init__("startup failed:\n" + "\n".join(f"  - {error}" for error in errors))

    @classmethod
    def of(cls, problems: Sequence[Problem]) -> StartupError:
        """The failure of a list of problems."""
        return cls([str(problem) for problem in problems], list(problems))


def first_leaf(exc: BaseException) -> BaseException:
    """The first exception of a (possibly nested) ``ExceptionGroup``, or ``exc`` itself."""
    while isinstance(exc, BaseExceptionGroup):
        group = cast("BaseExceptionGroup[BaseException]", exc)
        if not group.exceptions:
            return group
        exc = group.exceptions[0]
    return exc


def exit_code_of(exc: BaseException) -> int:
    """The exit status for ``exc``."""
    leaf = first_leaf(exc)
    match leaf:
        case KeyboardInterrupt():
            return 130
        case BrokenPipeError():
            return 141
        case SystemExit():
            code = leaf.code
            if code is None:
                return 0
            return code if isinstance(code, int) else 1
        case NarthexError():
            return leaf.exit_code
        case _:
            return 1


def failure_body(exc: BaseException) -> dict[str, Any]:
    """The JSON body of a failure: kind, code, message, exit code and the hint when there is one."""
    leaf = first_leaf(exc)
    code = exit_code_of(exc)
    if isinstance(leaf, KeyboardInterrupt):
        return {"kind": "interrupted", "code": "KeyboardInterrupt", "message": "interrupted", "exit_code": code}
    body: dict[str, Any] = {
        "kind": leaf.kind if isinstance(leaf, NarthexError) else "internal",
        "code": type(leaf).__name__,
        "message": str(leaf),
        "exit_code": code,
    }
    if isinstance(leaf, NarthexError) and leaf.hint is not None:
        body["hint"] = leaf.hint
    return body


def check_text(text: Any, *, source: str) -> str:
    """A renderer's result must be text."""
    if not isinstance(text, str):
        raise OutputError(f"renderer {source} returned {type(text).__name__}, expected str")
    return text


_defining_ourselves = False
