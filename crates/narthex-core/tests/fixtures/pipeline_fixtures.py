"""The pipeline fixtures (task-34), replayed through the native pipeline.

One file under ``pipeline/``, produced by narthex itself:

* ``cases.json`` -- a document, a command line, a scripted host, the
  scripts of every function that crosses, and the answer the Rust
  pipeline must produce: the exit code, the records, the bytes on stdout
  and stderr, and the trace of what crossed -- hooks, handlers, providers
  and prompts, in the order they ran. The expectations come from the
  implementation itself, driven through ``native.drive`` with a scripted
  host: the Python half of the PyO3 seam runs here for real, and the
  committed answers -- the pure-Python oracle's until task-71 -- are the
  contract. Editing the docstring moves each function's ``line``; regenerate.

Every crossing is a module-level function: the Python app runs it for real,
and the Rust mock runs the script beside it in ``cases.json`` under the same
``module:qualname`` key. The trace is what those functions log, which is what
makes the order -- before hooks root inwards, providers depth-first through
the graph, generators unwound last in first out, prompts between them --
visible as bytes.

The stage runner is ``crates/narthex-core/tests/pipeline.rs``; the freshness test is ``tools/tests/test_pipeline_fixtures.py``.

Regenerate from the repository root with::

    python -c "import sys; sys.path.insert(0, 'crates/narthex-core/tests/fixtures'); import pipeline_fixtures; pipeline_fixtures.write_all()"
"""

from __future__ import annotations

import asyncio
import io
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# The package under test and the fixture module this one reads beside it --
# both reached from the file itself, so the module imports the same way from
# a script, from ``python -c`` and from the freshness test's loader.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "packages" / "narthex" / "src"))

import ir_documents  # noqa: E402

from narthex import App, AppContext, Depends, Field, NarthexError, Option, Outcome, Refused  # noqa: E402
from narthex.core.declarations.field import UNSET  # noqa: E402
from narthex.core.errors import UsageError  # noqa: E402
from narthex.output.plain import PlainOutput  # noqa: E402
from narthex.runtime.context import Plan  # noqa: E402, TC001  # runtime reflection
from narthex.runtime.models import PromptSpec  # noqa: E402, TC001
from narthex.runtime.native import drive  # noqa: E402

#: The repository root: ``file`` in a document is relative to it.
ROOT = Path(__file__).resolve().parents[4]

#: What the functions below log, in order: the trace the Rust mock must
#: produce from the same scripts.
trace: list[str] = []


class Ctx(AppContext[Any]):
    """The context of the apps below."""


class ScriptedHost:
    """A host whose answers are scripted, and whose crossings are the trace.

    It implements the protocol ``drive`` needs the way ``TerminalHost``
    does, minus the terminal: prompts take their answer from the script,
    a line that cannot be asked gets the usage error Python's
    ``Interaction`` raises, and everything a fixture does not observe
    (progress, console lines) is a no-op.
    """

    def __init__(self, script: dict[str, Any]) -> None:
        self.script = script
        self._stdout = io.StringIO()
        self._stderr = io.StringIO()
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
        if self._no_input:
            return False
        return bool(self.script.get("interactive", False))

    @property
    def cancelled(self) -> bool:
        return False

    @property
    def width(self) -> int:
        return int(self.script.get("width", 80))

    @property
    def color(self) -> bool:
        return False

    @property
    def tty(self) -> bool:
        return bool(self.script.get("tty", False))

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
        for answer in self.script.get("answers", []):
            if answer["label"] == spec.label:
                trace.append(f"ask {spec.label}")
                return answer["value"]
        raise AssertionError(f"no scripted answer for {spec.label!r}")

    def confirm(self, message: str, *, default: bool = False) -> bool:
        raise AssertionError(f"confirm is not scripted: {message}")

    def write(self, text: str) -> None:
        self._stderr.write(text)

    def progress(self, event: Any) -> None:
        return None

    def flush(self, *, force: bool = False) -> None:
        return None

    def finish(self) -> None:
        return None


@dataclass
class Case:
    """One fixture: the app, the line, the host's script, and what the run answers."""

    name: str
    argv: list[str]
    app: App[Any]
    #: Every function that crosses, as ``module:qualname`` to the script
    #: the Rust mock runs: logs, the value or failure it answers with,
    #: a provider's plan, its disposer.
    functions: dict[str, Any] = field(default_factory=dict)
    host: dict[str, Any] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    version: str | None = None

    def run(self) -> dict[str, Any]:
        """Run this case through the native pipeline and answer with the fixture."""
        trace.clear()
        host = ScriptedHost(self.host)
        code, records = asyncio.run(
            drive(self.app, self.argv, host=host, env=self.env, cwd=Path(".")),
        )
        expected = {
            "exit_code": code,
            "records": records,
            "stdout": host.stdout.getvalue(),
            "stderr": host.stderr.getvalue(),
            "trace": list(trace),
        }
        return {
            "name": self.name,
            "document": self.app.document(base=ROOT),
            "argv": self.argv,
            "env": self.env,
            "version": self.version,
            "functions": self.functions,
            "host": self.host,
            "expected": expected,
        }


# --- the functions that cross, at module level so the IR names them
# --- ``pipeline_fixtures.<name>`` and both sides script them by that key.

# hooks order -------------------------------------------------------------


def hooks_root_before(ctx: Ctx) -> None:
    trace.append("before root")


async def hooks_root_after(ctx: Ctx, outcome: Outcome) -> None:
    trace.append("after root")


def hooks_sub_before() -> None:
    trace.append("before sub")


def hooks_sub_after(outcome: Outcome) -> None:
    trace.append("after sub")


def hooks_handler() -> str:
    trace.append("handler")
    return "ok"


# before refuses ----------------------------------------------------------


def refusing_before(ctx: Ctx) -> None:
    raise Refused("not today", hint="try tomorrow")


def refusing_after(ctx: Ctx, outcome: Outcome) -> None:
    trace.append(f"after {outcome.exit_code}")


def needs_name(name: str = Field(prompt="Name")) -> str:
    return name


# after sees the outcome --------------------------------------------------


def sees_after(ctx: Ctx, outcome: Outcome) -> None:
    trace.append(f"after {outcome.exit_code} {outcome.records}")


def sees_handler() -> str:
    return "fine"


# after hook fails --------------------------------------------------------


def failing_after(outcome: Outcome) -> None:
    raise Refused("the output is not acceptable")


def ok_handler() -> str:
    return "ok"


# first failure wins ------------------------------------------------------


def winning_after(outcome: Outcome) -> None:
    raise Refused("hook failed")


def failing_handler() -> None:
    raise NarthexError("command failed")


# DI: cache, chain, LIFO -------------------------------------------------


def get_shared(ctx: Ctx) -> str:
    trace.append("provide shared")
    return "shared"


def get_chained(shared: str = Depends(get_shared)) -> str:
    trace.append("enter chained")
    return "chained:" + shared


def get_one() -> str:
    trace.append("enter one")
    yield "one"
    trace.append("exit one")


def get_two() -> str:
    trace.append("enter two")
    yield "two"
    trace.append("exit two")


def di_handler(
    a: str = Depends(get_shared),
    b: str = Depends(get_shared),
    c: str = Depends(get_chained),
    one: str = Depends(get_one),
    two: str = Depends(get_two),
) -> str:
    trace.append("handler")
    return f"{a}{b}{c}{one}{two}"


# DI: use_cache=False -----------------------------------------------------


def get_fresh() -> str:
    trace.append("provide fresh")
    return "fresh"


def fresh_handler(
    first: str = Depends(get_fresh, use_cache=False),
    second: str = Depends(get_fresh, use_cache=False),
) -> str:
    return f"{first}{second}"


# DI: the failure is thrown into the generators ---------------------------


def watched() -> str:
    trace.append("enter watched")
    try:
        yield "v"
    except NarthexError:
        trace.append("saw command failed")


def throwing_handler(w: str = Depends(watched)) -> None:
    raise NarthexError("command failed")


# DI: an unwind failure replaces the run's --------------------------------


def replacing() -> str:
    trace.append("enter replacing")
    try:
        yield "v"
    except NarthexError:
        trace.append("cleanup")
        raise Refused("cleanup refused")  # noqa: B904  # the fixture scripts the replacement failure


def replacing_handler(w: str = Depends(replacing)) -> None:
    raise NarthexError("command failed")


# environment -------------------------------------------------------------


def env_handler(mode: str = Option("fast", env="DEMO_MODE")) -> str:
    return mode


# help and version --------------------------------------------------------


def show_handler() -> str:
    """Show one thing."""
    return "shown"


def go_handler() -> str:
    """Go one place."""
    return "went"


# records -----------------------------------------------------------------


def record_handler() -> dict[str, Any]:
    return {"name": "invoice", "total": 12}


def rows_handler() -> list[dict[str, Any]]:
    return [{"name": "a", "n": 1}, {"name": "b", "n": 2}]


# dry-run plan ------------------------------------------------------------


def dry_run_handler(plan: Plan) -> None:
    with plan:
        plan.step("add an invoice", lambda: None)
        plan.step("send it", lambda: None)


# unknown option ----------------------------------------------------------


def silent_handler() -> str:
    return "never"


# --- the apps --------------------------------------------------------------


def plain(name: str, *, version: str = "") -> App[Any]:
    """One app with nothing declared yet: every case adds its own commands."""
    return App(name, ctx=Ctx, output=PlainOutput(), version=version)


def help_app(*, version: str = "") -> App[Any]:
    """The app the help and version fixtures run: one command, one group."""
    app = plain("demo", version=version)
    app.cmd("show")(show_handler)
    tools = App("tools", ctx=Ctx, output=PlainOutput())
    tools.cmd("go")(go_handler)
    app.include(tools)
    return app


# --- the cases -------------------------------------------------------------


def hooks_order() -> Case:
    app = plain("demo")
    sub = App("sub", ctx=Ctx, output=PlainOutput())
    app.before(hooks_root_before)
    app.after(hooks_root_after)
    sub.before(hooks_sub_before)
    sub.after(hooks_sub_after)
    sub.cmd("go")(hooks_handler)
    app.include(sub)
    return Case(
        "hooks-order",
        ["sub", "go"],
        app,
        functions={
            "pipeline_fixtures:hooks_root_before": {"log": ["before root"]},
            "pipeline_fixtures:hooks_root_after": {"log": ["after root"]},
            "pipeline_fixtures:hooks_sub_before": {"log": ["before sub"]},
            "pipeline_fixtures:hooks_sub_after": {"log": ["after sub"]},
            "pipeline_fixtures:hooks_handler": {"log": ["handler"], "returns": "ok"},
        },
    )


def before_refuses() -> Case:
    app = plain("demo")
    app.before(refusing_before)
    app.after(refusing_after)
    app.cmd("go")(needs_name)
    return Case(
        "before-refuses",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:refusing_before": {
                "error": {"kind": "refused", "message": "not today", "hint": "try tomorrow"},
            },
            "pipeline_fixtures:refusing_after": {"log": ["after 3"]},
            "pipeline_fixtures:needs_name": {"returns": "acme"},
        },
        host={"interactive": True},
    )


def after_sees_outcome() -> Case:
    app = plain("demo")
    app.after(sees_after)
    app.cmd("go")(sees_handler)
    return Case(
        "after-sees-outcome",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:sees_after": {"log": ["after 0 ['fine']"]},
            "pipeline_fixtures:sees_handler": {"returns": "fine"},
        },
    )


def after_hook_fails() -> Case:
    app = plain("demo")
    app.after(failing_after)
    app.cmd("go")(ok_handler)
    return Case(
        "after-hook-fails",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:failing_after": {
                "error": {"kind": "refused", "message": "the output is not acceptable"},
            },
            "pipeline_fixtures:ok_handler": {"returns": "ok"},
        },
    )


def first_failure_wins() -> Case:
    app = plain("demo")
    app.after(winning_after)
    app.cmd("go")(failing_handler)
    return Case(
        "first-failure-wins",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:winning_after": {
                "error": {"kind": "refused", "message": "hook failed"},
            },
            "pipeline_fixtures:failing_handler": {
                "error": {"kind": "internal", "message": "command failed"},
            },
        },
    )


def di_cache_chain_lifo() -> Case:
    app = plain("demo")
    app.cmd("go")(di_handler)
    return Case(
        "di-cache-chain-lifo",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:get_shared": {"log": ["provide shared"], "value": "shared"},
            "pipeline_fixtures:get_chained": {
                "log": ["enter chained"],
                "params": [{"name": "shared", "need": {"value": ["pipeline_fixtures", "get_shared", True]}}],
                "value": "chained:shared",
            },
            "pipeline_fixtures:get_one": {
                "log": ["enter one"],
                "value": "one",
                "exit": {"on_clean": {"log": "exit one"}},
            },
            "pipeline_fixtures:get_two": {
                "log": ["enter two"],
                "value": "two",
                "exit": {"on_clean": {"log": "exit two"}},
            },
            "pipeline_fixtures:di_handler": {
                "log": ["handler"],
                "returns": "sharedsharedchained:sharedonetwo",
            },
        },
    )


def di_fresh() -> Case:
    app = plain("demo")
    app.cmd("go")(fresh_handler)
    return Case(
        "di-fresh",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:get_fresh": {"log": ["provide fresh"], "value": "fresh"},
            "pipeline_fixtures:fresh_handler": {"returns": "freshfresh"},
        },
    )


def di_failure_thrown_in() -> Case:
    app = plain("demo")
    app.cmd("go")(throwing_handler)
    return Case(
        "di-failure-thrown-in",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:watched": {
                "log": ["enter watched"],
                "value": "v",
                "exit": {"on_error": {"log": "saw command failed"}},
            },
            "pipeline_fixtures:throwing_handler": {
                "error": {"kind": "internal", "message": "command failed"},
            },
        },
    )


def di_unwind_replaces() -> Case:
    app = plain("demo")
    app.cmd("go")(replacing_handler)
    return Case(
        "di-unwind-replaces",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:replacing": {
                "log": ["enter replacing"],
                "value": "v",
                "exit": {
                    "on_error": {
                        "log": "cleanup",
                        "error": {"kind": "refused", "message": "cleanup refused"},
                    },
                },
            },
            "pipeline_fixtures:replacing_handler": {
                "error": {"kind": "internal", "message": "command failed"},
            },
        },
    )


def prompt_answered() -> Case:
    app = plain("demo")
    app.cmd("go")(needs_name)
    return Case(
        "prompt-answered",
        ["go"],
        app,
        functions={"pipeline_fixtures:needs_name": {"returns": "acme"}},
        host={"interactive": True, "answers": [{"label": "Name", "value": "acme"}]},
    )


def prompt_refused() -> Case:
    app = plain("demo")
    app.cmd("go")(needs_name)
    return Case(
        "prompt-refused",
        ["go"],
        app,
        functions={"pipeline_fixtures:needs_name": {"returns": "acme"}},
    )


def env_beats_default() -> Case:
    app = plain("demo")
    app.cmd("go")(env_handler)
    return Case(
        "env-beats-default",
        ["go"],
        app,
        functions={"pipeline_fixtures:env_handler": {"returns": "slow"}},
        env={"DEMO_MODE": "slow"},
    )


def help_asked() -> Case:
    return Case("help-asked", ["--help"], help_app(), functions={})


def help_group_without_command() -> Case:
    return Case("help-group-without-command", ["tools"], help_app(), functions={})


def help_json_asked() -> Case:
    return Case("help-json-asked", ["--json", "--help"], help_app(), functions={})


def help_json_group() -> Case:
    return Case("help-json-group", ["--json", "tools"], help_app(), functions={})


def version_answered() -> Case:
    return Case("version-answered", ["--version"], help_app(version="1.2.3"), version="1.2.3", functions={})


def version_unknown() -> Case:
    return Case("version-unknown", ["--version"], help_app(), functions={})


def json_records() -> Case:
    app = plain("demo")
    app.cmd("go")(record_handler)
    return Case(
        "json-records",
        ["--json", "go"],
        app,
        functions={"pipeline_fixtures:record_handler": {"returns": {"name": "invoice", "total": 12}}},
    )


def pipe_records() -> Case:
    app = plain("demo")
    app.cmd("go")(rows_handler)
    return Case(
        "pipe-records",
        ["go"],
        app,
        functions={
            "pipeline_fixtures:rows_handler": {
                "returns": [{"name": "a", "n": 1}, {"name": "b", "n": 2}],
            },
        },
    )


def dry_run() -> Case:
    app = plain("demo")
    app.cmd("go")(dry_run_handler)
    return Case(
        "dry-run",
        ["--dry-run", "go"],
        app,
        functions={"pipeline_fixtures:dry_run_handler": {"plan": ["add an invoice", "send it"]}},
    )


def unknown_option() -> Case:
    app = plain("demo")
    app.cmd("go")(silent_handler)
    return Case(
        "unknown-option",
        ["go", "--nope"],
        app,
        functions={"pipeline_fixtures:silent_handler": {"returns": "never"}},
    )


def cases() -> list[Case]:
    """Every fixture case, in the order they are written."""
    return [
        hooks_order(),
        before_refuses(),
        after_sees_outcome(),
        after_hook_fails(),
        first_failure_wins(),
        di_cache_chain_lifo(),
        di_fresh(),
        di_failure_thrown_in(),
        di_unwind_replaces(),
        prompt_answered(),
        prompt_refused(),
        env_beats_default(),
        help_asked(),
        help_group_without_command(),
        help_json_asked(),
        help_json_group(),
        version_answered(),
        version_unknown(),
        json_records(),
        pipe_records(),
        dry_run(),
        unknown_option(),
    ]


def all() -> dict[str, str]:
    """Every file this module produces: name to fixture text."""
    return {"cases": ir_documents._dump({"cases": [case.run() for case in cases()]})}


def write_all() -> None:
    """Write every fixture file this module produces."""
    fixtures = Path(__file__).resolve().parent / "pipeline"
    fixtures.mkdir(exist_ok=True)
    for name, text in all().items():
        (fixtures / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    write_all()
