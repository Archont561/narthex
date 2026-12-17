"""``narthex.testing``: what an app's own tests run its commands with.

The harness the framework's scenarios use is the API an app's tests use too::

    from narthex.testing import run

    def test_total():
        result = run(app, "total", "10")
        assert result.code == 0
        assert result.record == {"total": 12}

``result`` is a ``Result``: the exit code, the records the command
returned, and what was written to stdout and stderr. A test that wants the
records compares them; one that wants the text reads ``out``.

What makes a test deterministic:

* ``replace`` gives a dependency, or a ``Depends`` it is declared with, a fake.
  The replacement is put back when the run is over, so two tests in one process
  do not see each other's fakes.
* ``width`` fixes the terminal width the text is laid out for, which is what
  ``COLUMNS`` would otherwise say.
* ``clock`` is a clock the app's own code reads, as ``ctx.clock()``; the
  framework itself never reads it, so nothing the framework writes depends on
  time. For the same reason there is nothing to fix about identifiers: the
  framework mints none.
"""

from __future__ import annotations

import io
import os
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from datetime import datetime
    from pathlib import Path

    from .app import App


class Result(NamedTuple):
    """What one command line produced: its exit code, its records, and what it wrote out and to stderr."""

    code: int
    records: list[Any]
    out: str
    err: str

    @property
    def record(self) -> Any:
        """The one record, for the common case of a command that returns one."""
        if len(self.records) != 1:
            raise LookupError(f"the command returned {len(self.records)} records, not one")
        return self.records[0]


def run(
    app: App[Any],
    *argv: str,
    stdin: str = "",
    env: Mapping[str, str] | None = None,
    interactive: bool = False,
    cwd: str | Path = ".",
    width: int | None = None,
    replace: Mapping[Callable[..., Any], Callable[..., Any]] | None = None,
    clock: Callable[[], datetime] | None = None,
    tty: bool = True,
) -> Result:
    """Run one command line of ``app`` and give back what it produced.

    ``stdin`` is what the app may read, so a prompt is answered from it;
    ``interactive`` forces prompting on. ``env`` is the environment the run
    sees, and an empty one by default, so a developer's own variables do not
    reach a test. ``replace`` and ``clock`` are put back when the run is over.

    ``tty`` says whether what it wrote is going to a person: true by default,
    because a test that reads ``result.out`` is one. ``tty=False`` is a pipe --
    and then a record is tab-separated, which is what
    ``run(app, "rows", tty=False)`` is for.
    """
    out, err = io.StringIO(), io.StringIO()
    seen = {} if env is None else dict(env)
    if width is not None:
        seen["COLUMNS"] = str(width)
    with _Given(app, replace), _Width(width), _Clock(app, clock):
        code, records = app.invoke(
            argv,
            stdout=out,
            stderr=err,
            stdin=io.StringIO(stdin),
            env=seen,
            cwd=cwd,
            interactive=interactive,
            tty=tty,
        )
    return Result(code, records, out.getvalue(), err.getvalue())


class _Given(AbstractContextManager["_Given"]):
    """The fakes of one run: put into the app, and taken out again whatever the run does."""

    def __init__(self, app: App[Any], replace: Mapping[Callable[..., Any], Callable[..., Any]] | None) -> None:
        self._app = app
        self._replace = replace
        self._before: dict[Callable[..., Any], Callable[..., Any]] = {}

    def __enter__(self) -> _Given:
        if self._replace:
            self._before = dict(self._app.dependency_overrides)
            self._app.dependency_overrides.update(self._replace)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._replace:
            self._app.dependency_overrides.clear()
            self._app.dependency_overrides.update(self._before)


class _Width(AbstractContextManager["_Width"]):
    """The width the text of one run is laid out for: ``COLUMNS`` while it runs, and then what it was."""

    def __init__(self, width: int | None) -> None:
        self._width = width
        self._before: str | None = None

    def __enter__(self) -> _Width:
        if self._width is not None:
            self._before = os.environ.get("COLUMNS")
            os.environ["COLUMNS"] = str(self._width)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._width is None:
            return
        if self._before is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = self._before


class _Clock(AbstractContextManager["_Clock"]):
    """The clock ``ctx.clock`` reads during one run, and then the one it read before."""

    def __init__(self, app: App[Any], clock: Callable[[], datetime] | None) -> None:
        self._app = app
        self._clock = clock
        self._before: Callable[[], datetime] | None = None

    def __enter__(self) -> _Clock:
        if self._clock is not None:
            self._before = self._app.clock
            self._app.clock = self._clock
        return self

    def __exit__(self, *exc: object) -> None:
        if self._before is not None:
            self._app.clock = self._before


__all__ = ["Result", "run"]
