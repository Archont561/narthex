"""The private Rust binding behind the public entries: the seam, tested on its own.

Every scenario in this package runs through ``narthex_native.run`` -- ``App.invoke``,
``App.run``, ``narthex.testing.run`` and the console script are all wired to it -- so
the behaviour of a command line is covered by the suite around this file. What is
pinned here is the seam itself, which no feature file can see:

* the public entries reach the binding, and there is no Python pipeline behind them
  to reach instead (``task-80`` put the public paths on the binding; ``task-71``
  deleted the other engine, so its absence is asserted rather than argued);
* a run owns its loop or borrows the caller's, and every task it started is drained
  before it answers, whichever loop it ran on;
* a Python failure keeps its kind and its message across the boundary;
* the objects a body produced come back across as themselves, so a renderer is
  handed the record a handler returned rather than a transcription of it.

The extension is private and built by maturin (``crates/narthex-py``); when it is
not importable these tests skip rather than pass.

Run from the package directory with the native extension installed::

    pytest tests/test_native_entries.py

The differential that used to live here -- every scenario run twice, once through the
Python engine and once through the binding -- is gone with the second engine. The
parity harness (``tools/src/narthex_repo/parity``) is what compares two independent
hosts now.
"""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

import pytest

narthex_native = pytest.importorskip(
    "narthex_native",
    reason="the private narthex-py extension is not built; the native seam suite did not run",
)

from narthex import App, AppContext, Option, Refused  # noqa: E402
from narthex.output.plain import PlainOutput  # noqa: E402
from narthex.runtime.models import PromptSpec  # noqa: E402, TC001
from narthex.runtime.native import HostAdapter, run_native  # noqa: E402


@dataclass
class Receipt:
    """A model a renderer and the codecs can name from module scope."""

    number: int
    total: Decimal
    at: datetime


class State(Enum):
    """An enumeration an input and a record can name from module scope."""

    FAST = "fast"
    SLOW = "slow"


class ScriptedHost:
    """The host these runs get: buffers, a width, and scripted prompt answers."""

    def __init__(self, answers: list[dict[str, Any]] | None = None, *, interactive: bool = False) -> None:
        self._stdout = io.StringIO()
        self._stderr = io.StringIO()
        self._answers = answers or []
        self._interactive = interactive
        self._no_input = False
        self._no_color = False

    @property
    def stdout(self) -> io.StringIO:
        return self._stdout

    @property
    def stderr(self) -> io.StringIO:
        return self._stderr

    @property
    def stdin(self) -> io.StringIO:
        return io.StringIO("")

    @property
    def interactive(self) -> bool:
        return self._interactive and not self._no_input

    @property
    def cancelled(self) -> bool:
        return False

    @property
    def width(self) -> int:
        return 80

    @property
    def color(self) -> bool:
        return False

    @property
    def tty(self) -> bool:
        return False

    @property
    def unicode(self) -> bool:
        return True

    def configure(self, *, no_input: bool, no_color: bool) -> None:
        self._no_input = no_input
        self._no_color = no_color

    def ask(self, spec: PromptSpec) -> Any:
        for answer in self._answers:
            if answer["label"] == spec.label:
                return answer["value"]
        raise AssertionError(f"no scripted answer for {spec.label!r}")

    def confirm(self, message: str, *, default: bool = False) -> bool:
        for answer in self._answers:
            if answer["label"] == message:
                return bool(answer["value"])
        return default

    def write(self, text: str) -> None:
        self._stderr.write(text)

    def progress(self, event: Any) -> None:
        return None

    def flush(self, *, force: bool = False) -> None:
        return None

    def finish(self) -> None:
        return None


def hello_app() -> App[Any]:
    app = App("demo", output=PlainOutput())

    @app.cmd
    def hello(name: str = Option("world", help="Who to greet")) -> str:
        """Say hello."""
        return f"Hello, {name}!"

    return app


# ------------------------------------------------------- one engine, no fallback


def test_the_python_engine_is_gone() -> None:
    """Task-71's AC #1 and #2, asserted as absence rather than as a promise.

    The import machinery is the witness: there is no module left to fall back to, so
    no entry point can reach one however the environment is set.
    """
    assert importlib.util.find_spec("narthex.runtime.engine") is None
    assert importlib.util.find_spec("narthex.runtime.argv") is None
    assert importlib.util.find_spec("narthex.runtime.depends") is None


def test_public_entry_points_execute_the_native_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    """The public harness is not a binding-only smoke test."""
    from narthex.testing import run as public_run

    app = hello_app()
    original = narthex_native.run
    calls: list[list[str]] = []

    def tracked(document: str, argv: list[str], **kwargs: Any) -> Any:
        calls.append(argv)
        return original(document, argv, **kwargs)

    monkeypatch.setattr(narthex_native, "run", tracked)
    result = public_run(app, "hello")
    assert result.code == 0
    assert result.record == "Hello, world!"
    assert calls == [["hello"]]

    with pytest.raises(SystemExit) as caught:
        app.run(["hello", "--name", "Ada"])
    assert caught.value.code == 0
    assert calls == [["hello"], ["hello", "--name", "Ada"]]


# ------------------------------------------------------------- loops and draining


def test_public_ainvoke_uses_the_callers_loop_and_drains_its_tasks() -> None:
    async def scenario() -> None:
        app = App("demo", output=PlainOutput())
        loop = asyncio.get_running_loop()
        answer = loop.create_future()
        answer.set_result("from the caller")
        background: asyncio.Task[None] | None = None

        @app.cmd
        async def hello() -> str:
            nonlocal background
            assert asyncio.get_running_loop() is loop
            background = asyncio.create_task(asyncio.sleep(60))
            return await answer

        out, err = io.StringIO(), io.StringIO()
        code, records = await app.ainvoke(
            ["hello"],
            stdout=out,
            stderr=err,
            stdin=io.StringIO(),
            env={},
            cwd=Path("."),
            interactive=False,
            tty=True,
        )
        assert (code, records) == (0, ["from the caller"])
        assert out.getvalue() == "from the caller\n"
        assert err.getvalue() == ""
        assert background is not None
        assert background.done()

    asyncio.run(scenario())


def test_sync_native_invocation_drains_its_owned_loop() -> None:
    app = App("demo", output=PlainOutput())
    background: asyncio.Task[None] | None = None

    @app.cmd
    async def hello() -> str:
        nonlocal background
        background = asyncio.create_task(asyncio.sleep(60))
        await asyncio.sleep(0)
        return "done"

    result = run_native(app, ["hello"], host=ScriptedHost(), env={}, cwd=Path("."))
    assert result.exit_code == 0
    assert result.records == ["done"]
    assert background is not None
    assert background.done()
    assert background.get_loop().is_closed()


def test_direct_native_entry_drains_its_owned_loop() -> None:
    app = App("demo", output=PlainOutput())
    background: asyncio.Task[None] | None = None

    @app.cmd
    async def hello() -> str:
        nonlocal background
        background = asyncio.create_task(asyncio.sleep(60))
        return "done"

    host = ScriptedHost()
    adapter = HostAdapter(app, host=host, env={}, cwd=Path("."), argv=["hello"])
    document = adapter.transport_document(app.document())
    try:
        outcome = narthex_native.run(
            json.dumps(document, ensure_ascii=False),
            ["hello"],
            env={},
            version=None,
            host=narthex_native.PyHost(adapter),
            width=80,
            tty=False,
            interactive=False,
            color=False,
            unicode=True,
            layout="plain",
        )
    finally:
        adapter.close()
    assert outcome["exit_code"] == 0
    assert json.loads(outcome["records"]) == ["done"]
    assert background is not None
    assert background.done()
    assert background.get_loop().is_closed()


# ------------------------------------------------------------- what crosses back


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "error",
    [Refused("the same refusal"), ValueError("the same foreign message")],
)
def test_python_failures_keep_kind_and_message(error: BaseException, asynchronous: bool) -> None:
    app = App("demo", output=PlainOutput())
    if asynchronous:

        @app.cmd
        async def fail() -> str:
            await asyncio.sleep(0)
            raise error

    else:

        @app.cmd
        def fail() -> str:
            raise error

    result = run_native(app, ["fail"], host=ScriptedHost(), env={}, cwd=Path("."))
    assert result.exit_code == getattr(error, "exit_code", 1)
    assert result.error is not None
    assert type(result.error) is type(error)
    assert str(result.error) == str(error)


def test_a_record_arrives_as_the_object_the_body_returned() -> None:
    """The crossing is JSON; what a caller reads back is the object, not a dict.

    This is what lets a renderer, a codec or a test treat a record as the app's own
    type instead of a transcription of it.
    """
    from narthex.testing import run as public_run

    app = App("demo", output=PlainOutput())

    @app.renderer(Receipt)
    def render_receipt(ctx: AppContext[Any], receipt: Receipt) -> str:
        return f"receipt {receipt.number}"

    @app.cmd
    def latest() -> Receipt:
        return Receipt(number=1, total=Decimal("2.5"), at=datetime(2026, 1, 1, tzinfo=UTC))

    result = public_run(app, "latest")
    assert result.code == 0
    assert result.out == "receipt 1\n"
    assert result.records == [Receipt(number=1, total=Decimal("2.5"), at=datetime(2026, 1, 1, tzinfo=UTC))]


def test_inspection_restores_repeatable_item_objects() -> None:
    app = App("demo", output=PlainOutput())

    @app.cmd
    def collect(tag: list[State] = Option([])) -> list[State]:
        """Collect states."""
        return tag

    words = ["collect", "--tag", "fast", "--tag", "slow"]
    adapter = HostAdapter.for_inspection(app, words)
    try:
        answer = json.loads(
            narthex_native.inspect(
                json.dumps(adapter.transport_document(app.document())),
                words,
                host=narthex_native.PyHost(adapter),
            )
        )
        assert answer["outcome"] == "run"
        assert adapter.decode_inspected(answer["values"]) == {"tag": [State.FAST, State.SLOW]}
    finally:
        adapter.close()
