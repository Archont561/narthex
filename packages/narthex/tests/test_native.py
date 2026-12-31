"""The Python runtime through the private Rust engine, against the Python reference.

Every scenario runs twice: once through ``narthex.runtime.engine.drive`` (the
reference) and once through :func:`narthex.runtime.native.run_native`, which
hands the same app's IR to ``narthex_native.run`` and hosts the Rust
``narthex-core`` pipeline through the Python Host SPI. What is compared is the
contract the milestone names: the exit code, the records, stdout and stderr.

The extension is private and built by maturin (``crates/narthex-py``); when it
is not importable these tests skip rather than pass, and the parity matrix
records the suite as not run.

Run from the package directory with the native extension installed::

    pytest tests/test_native.py
"""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Literal

import pytest

narthex_native = pytest.importorskip(
    "narthex_native",
    reason="the private narthex-py extension is not built; the native differential suite did not run",
)

from narthex import (  # noqa: E402
    App,
    AppContext,
    Argument,
    Depends,
    Field,
    NarthexError,
    NotFound,
    Option,
    Outcome,
    Refused,
    Secret,
)
from narthex.core.declarations.field import UNSET  # noqa: E402
from narthex.core.errors import Conflict, UsageError  # noqa: E402
from narthex.output.plain import PlainOutput  # noqa: E402
from narthex.runtime.context import Plan  # noqa: E402
from narthex.runtime.engine import drive  # noqa: E402
from narthex.runtime.models import PromptSpec  # noqa: E402, TC001
from narthex.runtime.native import HostAdapter, run_native  # noqa: E402


@dataclass
class Invoice:
    """A model a renderer and the codecs can name from module scope."""

    number: int
    total: Decimal


class State(Enum):
    """An enumeration an input and a record can name from module scope."""

    FAST = "fast"
    SLOW = "slow"


class ScriptedHost:
    """The host both runs get: buffers, a width, and scripted prompt answers."""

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
        if not self.interactive:
            if spec.default is not UNSET:
                return spec.default
            raise UsageError(f"missing {spec.what}")
        for answer in self._answers:
            if answer["label"] == spec.label:
                return answer["value"]
        raise AssertionError(f"no scripted answer for {spec.label!r}")

    def confirm(self, message: str, *, default: bool = False) -> bool:
        if not self.interactive:
            return default
        for answer in self._answers:
            if answer["label"] == message:
                return bool(answer["value"])
        raise AssertionError(f"no scripted answer for {message!r}")

    def write(self, text: str) -> None:
        self._stderr.write(text)

    def progress(self, event: Any) -> None:
        return None

    def flush(self, *, force: bool = False) -> None:
        return None

    def finish(self) -> None:
        return None


@dataclass
class Observation:
    """One run's answer on the four compared channels."""

    code: int
    records: list[Any]
    stdout: str
    stderr: str


def reference(factory: Any, argv: list[str], *, env: dict[str, str] | None = None, **host: Any) -> Observation:
    """Run the app through the Python engine and answer what it produced."""
    host_instance = ScriptedHost(**host)
    code, records = asyncio.run(drive(factory(), argv, host=host_instance, env=env or {}, cwd=Path(".")))
    return Observation(code, records, host_instance.stdout.getvalue(), host_instance.stderr.getvalue())


def native(factory: Any, argv: list[str], *, env: dict[str, str] | None = None, **host: Any) -> Observation:
    """Run the same app through the Rust core and answer what it produced."""
    host_instance = ScriptedHost(**host)
    result = run_native(factory(), argv, host=host_instance, env=env or {}, cwd=Path("."))
    return Observation(result.exit_code, result.records, host_instance.stdout.getvalue(), host_instance.stderr.getvalue())


def assert_same(factory: Any, argv: list[str], *, env: dict[str, str] | None = None, **host: Any) -> None:
    """Both implementations answer identically on every compared channel."""
    want = reference(factory, argv, env=env, **host)
    got = native(factory, argv, env=env, **host)
    assert got == want, f"{argv}:\nreference {want}\nnative    {got}"


# ------------------------------------------------------------------ fixtures


def hello_app() -> App[Any]:
    app = App("demo", output=PlainOutput())

    @app.cmd
    def hello(name: str = Option("world", help="Who to greet")) -> str:
        """Say hello."""
        return f"Hello, {name}!"

    return app


def test_simple_invocation_and_json() -> None:
    assert_same(hello_app, ["hello"])
    assert_same(hello_app, ["hello", "--name", "Ada"])
    assert_same(hello_app, ["--json", "hello"])
    assert_same(hello_app, ["--json", "hello", "--name=Ada"])


def test_positional_and_typed_inputs() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def total(amount: int = Argument(), tax: float = 2.5, loud: bool = False) -> dict[str, Any]:
            """Add up."""
            return {"amount": amount, "tax": tax, "loud": loud, "total": amount + tax}

        return app

    assert_same(factory, ["total", "10"])
    assert_same(factory, ["total", "10", "--tax", "0.5", "--loud"])
    assert_same(factory, ["--json", "total", "10", "--tax", "0.5"])
    assert_same(factory, ["total"])
    assert_same(factory, ["total", "not-a-number"])
    assert_same(factory, ["total", "10", "--loud=maybe"])


def test_repeatable_input() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def collect(tag: list[str] = Option([], help="A tag")) -> list[str]:
            """Collect tags."""
            return tag

        return app

    assert_same(factory, ["collect"])
    assert_same(factory, ["collect", "--tag", "a", "--tag", "b"])
    assert_same(factory, ["--json", "collect", "--tag=a"])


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


def test_records_and_tables() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def record() -> dict[str, Any]:
            """One record."""
            return {"name": "invoice", "total": 12}

        @app.cmd
        def rows() -> list[dict[str, Any]]:
            """A table."""
            return [{"name": "a", "n": 1}, {"name": "b", "n": 2}]

        @app.cmd
        def lines() -> list[str]:
            """Lines."""
            return ["a", "b"]

        return app

    for argv in (["record"], ["rows"], ["lines"], ["--json", "record"], ["--json", "rows"], ["--table", "rows"]):
        assert_same(factory, list(argv))


def test_help_version_and_json_help() -> None:
    assert_same(hello_app, ["--help"])
    assert_same(hello_app, ["hello", "--help"])
    assert_same(hello_app, ["--json", "--help"])
    assert_same(hello_app, ["--version"])


def versioned_app() -> App[Any]:
    app = App("demo", version="1.2.3", output=PlainOutput())

    @app.cmd
    def hello() -> str:
        """Say hello."""
        return "hi"

    return app


def test_version_uses_the_apps_version() -> None:
    assert_same(versioned_app, ["--version"])


def test_unknown_command_and_option() -> None:
    assert_same(hello_app, ["nope"])
    assert_same(hello_app, ["hello", "--nope"])
    assert_same(hello_app, ["hello", "extra"])


def failing_app() -> App[Any]:
    app = App("demo", output=PlainOutput())

    @app.cmd
    def refused() -> str:
        """Refuse."""
        raise Refused("not today", hint="try tomorrow")

    @app.cmd
    def missing() -> str:
        """Not found."""
        raise NotFound("no such invoice")

    @app.cmd
    def conflict() -> str:
        """Conflict."""
        raise Conflict("already closed")

    @app.cmd
    def usage() -> str:
        """Usage."""
        raise UsageError("bad input")

    @app.cmd
    def internal() -> str:
        """Internal."""
        raise NarthexError("command failed")

    @app.cmd
    def foreign() -> str:
        """Foreign."""
        raise ValueError("a plain bug")

    @app.cmd
    def exiting() -> str:
        """Exit."""
        raise SystemExit(7)

    return app


@pytest.mark.parametrize("command", ["refused", "missing", "conflict", "usage", "internal", "foreign", "exiting"])
def test_failures_match(command: str) -> None:
    assert_same(failing_app, [command])
    assert_same(failing_app, ["--json", command])


def test_async_handler_and_provider() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        async def get_value() -> str:
            await asyncio.sleep(0)
            return "provided"

        @app.cmd
        async def hello(value: str = Depends(get_value)) -> str:
            """Say hello."""
            await asyncio.sleep(0)
            return f"hello {value}"

        return app

    assert_same(factory, ["hello"])
    assert_same(factory, ["--json", "hello"])


def dependency_app() -> App[Any]:
    app = App("demo", output=PlainOutput())
    events: list[str] = []
    app.events = events  # type: ignore[attr-defined]

    def get_shared() -> str:
        events.append("shared")
        return "shared"

    def get_chained(shared: str = Depends(get_shared)) -> str:
        events.append("chained")
        return "chained:" + shared

    def get_one() -> Any:
        events.append("enter one")
        yield "one"
        events.append("exit one")

    def get_two() -> Any:
        events.append("enter two")
        yield "two"
        events.append("exit two")

    @app.cmd
    def go(
        a: str = Depends(get_shared),
        b: str = Depends(get_shared),
        c: str = Depends(get_chained),
        one: str = Depends(get_one),
        two: str = Depends(get_two),
    ) -> str:
        """Go."""
        events.append("handler")
        return f"{a}{b}{c}{one}{two}"

    return app


def test_dependency_graph_cache_and_unwind() -> None:
    assert_same(dependency_app, ["go"])


def test_generator_provider_sees_the_failure() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())
        events: list[str] = []
        app.events = events  # type: ignore[attr-defined]

        def watched() -> Any:
            events.append("enter")
            try:
                yield "v"
            except NarthexError:
                events.append("saw failure")

        @app.cmd
        def go(w: str = Depends(watched)) -> None:
            """Fail."""
            raise NarthexError("command failed")

        return app

    assert_same(factory, ["go"])


def test_dependency_override() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def get_value() -> str:
            return "real"

        @app.cmd
        def hello(value: str = Depends(get_value)) -> str:
            """Say hello."""
            return value

        app.dependency_overrides[get_value] = lambda: "fake"
        return app

    assert_same(factory, ["hello"])


def test_prompts() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def hello(name: str = Field(prompt="Name")) -> str:
            """Say hello."""
            return f"hello {name}"

        return app

    assert_same(factory, ["hello"])
    assert_same(factory, ["hello"], answers=[{"label": "Name", "value": "Ada"}], interactive=True)
    assert_same(factory, ["--no-input", "hello"])


def test_environment_input() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def mode(value: str = Option("fast", env="DEMO_MODE")) -> str:
            """The mode."""
            return value

        return app

    assert_same(factory, ["mode"], env={"DEMO_MODE": "slow"})
    assert_same(factory, ["mode"], env={})
    assert_same(factory, ["mode", "--value", "flag"], env={"DEMO_MODE": "slow"})


def test_hooks_and_outcome() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())
        events: list[str] = []
        app.events = events  # type: ignore[attr-defined]

        @app.before
        def before(ctx: AppContext) -> None:
            events.append("before")

        @app.after
        async def after(ctx: AppContext, outcome: Outcome) -> None:
            events.append(f"after {outcome.exit_code} {outcome.records}")

        @app.cmd
        def go() -> str:
            """Go."""
            events.append("handler")
            return "ok"

        return app

    assert_same(factory, ["go"])


def test_before_refusal_and_after_failure() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.before
        def before() -> None:
            raise Refused("not today", hint="try tomorrow")

        @app.cmd
        def go() -> str:
            """Go."""
            return "ok"

        return app

    assert_same(factory, ["go"])

    def failing_after() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.after
        def after(outcome: Outcome) -> None:
            raise Refused("the output is not acceptable")

        @app.cmd
        def go() -> str:
            """Go."""
            return "ok"

        return app

    assert_same(failing_after, ["go"])


def test_sub_app() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())
        tools = App("tools", output=PlainOutput())

        @tools.cmd
        def go() -> str:
            """Go."""
            return "went"

        app.include(tools)
        return app

    assert_same(factory, ["tools", "go"])
    assert_same(factory, ["tools", "--help"])


def test_context_and_console() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def show(ctx: AppContext) -> dict[str, Any]:
            """Show the context."""
            ctx.console.print("a console line")
            return {
                "command": ctx.command,
                "argv": list(ctx.argv),
                "env": dict(ctx.env),
                "json": ctx.json,
                "width": ctx.width,
            }

        return app

    assert_same(factory, ["show"], env={"A": "1"})
    assert_same(factory, ["--json", "show"], env={"A": "1"})


def test_ctx_output_and_render() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def go(ctx: AppContext) -> str:
            """Emit as it goes."""
            ctx.output({"step": 1})
            ctx.output([{"step": 2}, {"step": 3}])
            return ctx.render("done")

        return app

    assert_same(factory, ["go"])
    assert_same(factory, ["--json", "go"])


def test_dry_run_plan() -> None:
    def proper() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def go(plan: Plan) -> None:
            """Declare steps."""
            with plan:
                plan.step("add an invoice", lambda: None)
                plan.step("send it", lambda: None)

        return app

    assert_same(proper, ["--dry-run", "go"])
    assert_same(proper, ["--dry-run", "--json", "go"])
    assert_same(proper, ["go"])


def test_custom_renderer() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.renderer(Invoice)
        def render_invoice(ctx: AppContext, value: Invoice) -> str:
            return f"#{value.number} ${value.total}"

        @app.cmd
        def invoice() -> Invoice:
            """One invoice."""
            return Invoice(7, Decimal("12.50"))

        return app

    assert_same(factory, ["invoice"])
    assert_same(factory, ["--json", "invoice"])


def test_typed_values() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def moments() -> dict[str, Any]:
            """Typed values."""
            return {
                "when": datetime(2026, 12, 3, 10, 0, tzinfo=UTC),
                "amount": Decimal("12.50"),
                "state": State.FAST,
            }

        @app.cmd
        def state(value: State = State.FAST) -> str:
            """An enum input."""
            return value.value

        return app

    assert_same(factory, ["moments"])
    assert_same(factory, ["--json", "moments"])
    assert_same(factory, ["state"])
    assert_same(factory, ["state", "--value", "slow"])
    assert_same(factory, ["state", "--value", "nope"])


def test_bytes_and_secret() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def blob() -> bytes:
            """Bytes."""
            return b"hello"

        @app.cmd
        def deploy(token: Secret[str]) -> dict[str, Any]:
            """Deploy."""
            return {"token": token}

        return app

    assert_same(factory, ["blob"])
    assert_same(factory, ["--json", "blob"])
    assert_same(factory, ["deploy", "s3cret"])
    assert_same(factory, ["--json", "deploy", "s3cret"])


def test_generator_handler_streams_records() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def rows() -> Iterator[dict[str, Any]]:
            """Yield rows."""
            yield {"n": 1}
            yield {"n": 2}

        return app

    assert_same(factory, ["rows"])
    assert_same(factory, ["--json", "rows"])


def test_default_factory() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def make_tags() -> list[str]:
            return ["a", "b"]

        @app.cmd
        def tags(tag: list[str] = Field(default_factory=make_tags)) -> list[str]:
            """Tags."""
            return tag

        return app

    assert_same(factory, ["tags"])


def test_default_factory_resolves_nested_generators() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def inner() -> Iterator[str]:
            yield "inner"

        def outer(dep: str = Depends(inner)) -> Iterator[str]:
            yield dep + "+outer"

        @app.cmd
        def go(value: str = Field(default_factory=outer)) -> str:
            return value

        return app

    assert_same(factory, ["go"])


def test_default_factory_supports_async_bodies() -> None:
    async def make_value() -> str:
        return "async"

    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def go(value: str = Field(default_factory=make_value)) -> str:
            return value

        return app

    assert_same(factory, ["go"])


def test_default_factory_failure_precedes_a_later_prompt() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def bad() -> str:
            raise NarthexError("factory failed")

        @app.cmd
        def go(*, first: str = Field(default_factory=bad), second: str) -> str:
            return first + second

        return app

    assert_same(factory, ["go"])


def test_default_factory_validator_runs_once() -> None:
    events: list[str] = []

    def check(value: str) -> None:
        events.append(f"validate:{value}")

    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def make() -> str:
            events.append("factory")
            return "ok"

        @app.cmd
        def go(value: str = Field(default_factory=make, validate=check)) -> str:
            events.append("handler")
            return value

        return app

    assert_same(factory, ["go"])
    assert events == ["factory", "validate:ok", "handler"] * 2


def test_default_factory_validation_unwinds_generator() -> None:
    events: list[str] = []

    def check(value: str) -> None:
        events.append("validate")
        raise ValueError("bad factory value")

    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def make() -> Iterator[str]:
            events.append("factory")
            try:
                yield "bad"
            except BaseException as exc:
                events.append(type(exc).__name__)
                raise
            finally:
                events.append("closed")

        @app.cmd
        def go(*, first: str = Field(default_factory=make, validate=check), second: str) -> str:
            return first + second

        return app

    assert_same(factory, ["go"])
    assert events == ["factory", "validate", "UsageError", "closed"] * 2


# ---------------------------------------------------- the second batch


@dataclass
class Config:
    """A settings model, named from module scope so its hints resolve."""

    name: str = "demo"
    count: int = 1


def test_after_hook_first_failure_wins() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.after
        def after(outcome: Outcome) -> None:
            raise Refused("hook failed")

        @app.cmd
        def go() -> None:
            """Fail first."""
            raise NarthexError("command failed")

        return app

    assert_same(factory, ["go"])
    assert_same(factory, ["--json", "go"])


def test_generator_unwind_failure_replaces_the_run_error() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        def replacing() -> Any:
            try:
                yield "v"
            except NarthexError:
                raise Refused("cleanup refused") from None

        @app.cmd
        def go(w: str = Depends(replacing)) -> None:
            """Fail."""
            raise NarthexError("command failed")

        return app

    assert_same(factory, ["go"])
    assert_same(factory, ["--json", "go"])


def test_async_generator_provider() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())
        events: list[str] = []
        app.events = events  # type: ignore[attr-defined]

        async def get_value() -> Any:
            events.append("enter")
            yield "async value"
            events.append("exit")

        @app.cmd
        def go(value: str = Depends(get_value)) -> str:
            """Go."""
            return value

        return app

    assert_same(factory, ["go"])


def test_literal_and_choices() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def go(mode: Literal["fast", "slow"] = "fast") -> str:
            """Go."""
            return mode

        @app.cmd
        def pick(color: Literal["red", "green", "blue"] = "red") -> str:
            """Pick."""
            return color

        return app

    assert_same(factory, ["go"])
    assert_same(factory, ["go", "--mode", "slow"])
    assert_same(factory, ["go", "--mode", "nope"])
    assert_same(factory, ["pick", "--color", "green"])
    assert_same(factory, ["pick", "--color", "yellow"])


class CustomContext(AppContext[Any]):
    """A context subclass named from module scope."""

    def __init__(self) -> None:
        self.marker = "custom"


def test_custom_context_class() -> None:
    def factory() -> App[Any]:
        app = App("demo", ctx=CustomContext, output=PlainOutput())

        @app.cmd
        def show(ctx: CustomContext) -> str:
            """Show."""
            return ctx.marker

        return app

    assert_same(factory, ["show"])


def test_ctx_ask_and_confirm() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def go(ctx: AppContext) -> dict[str, Any]:
            """Ask."""
            answer = ctx.ask("Your name", default="world")
            confirmed = ctx.confirm("Continue?", default=False)
            return {"answer": answer, "confirmed": confirmed}

        return app

    assert_same(factory, ["go"])
    assert_same(
        factory,
        ["go"],
        answers=[
            {"label": "Your name", "value": "Ada"},
            {"label": "Continue?", "value": True},
        ],
        interactive=True,
    )


def test_settings_and_overrides() -> None:
    from narthex import Settings

    def factory() -> App[Any]:
        app = App("demo", settings=Settings(Config), output=PlainOutput())

        @app.cmd
        def show(ctx: AppContext) -> dict[str, Any]:
            """Show the settings."""
            return {"name": ctx.settings.name, "count": ctx.settings.count}

        return app

    assert_same(factory, ["show"])
    assert_same(factory, ["--set", "name=other", "--set", "count=3", "show"])
    assert_same(factory, ["--json", "show"])


def test_origins() -> None:
    def factory() -> App[Any]:
        app = App("demo", output=PlainOutput())

        @app.cmd
        def show(ctx: AppContext, name: str = "world") -> list[str]:
            """Show where the input came from."""
            return [origin.source for origin in ctx.origins]

        return app

    assert_same(factory, ["show"])
    assert_same(factory, ["show", "--name", "Ada"])


def test_public_entry_points_execute_the_native_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    """The public harness is not a second engine or a binding-only smoke test."""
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


def test_public_entries_do_not_fall_back_to_the_python_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """The differential oracle is not a hidden production fallback."""
    import narthex.runtime.engine as python_engine
    from narthex.testing import run as public_run

    def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the public entry used the Python engine fallback")

    monkeypatch.setattr(python_engine, "drive", forbidden)
    monkeypatch.setattr(python_engine, "cli", forbidden)
    result = public_run(hello_app(), "hello")
    assert result.code == 0
    assert result.record == "Hello, world!"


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


def test_list_items_keep_their_python_shape_for_renderers() -> None:
    from narthex.testing import run as public_run

    app = App("demo", output=PlainOutput())

    @app.renderer(Invoice)
    def render_invoice(ctx: AppContext, invoice: Invoice) -> str:
        return f"invoice {invoice.number}"

    @app.cmd
    def rows() -> list[Invoice]:
        return [Invoice(number=1, total=Decimal("2.5"))]

    result = public_run(app, "rows", tty=True)
    assert result.code == 0
    assert result.out == "invoice 1\n"
    assert result.records == [[Invoice(number=1, total=Decimal("2.5"))]]
