"""The help and failure fixtures (task-32), written by the Python reference.

Two files under ``fixtures/``, both produced by narthex's own code:

* ``help/cases.json`` -- one case per (node, width): the app's manifest inline,
  the node's path from the root, ``help_context`` as the template receives it,
  the built-in template's bytes, and those bytes wrapped the way the output
  port wraps them for a terminal of that width. The expectations come from
  ``narthex.output.help`` and ``narthex.output.rich`` themselves, so the Rust
  renderer is judged against Python's answer, not against a re-reading of the
  template.
* ``errors/cases.json`` -- one case per failure kind: how to build the
  exception, the exit status ``exit_code_of`` picks, the JSON body
  ``failure_body`` writes, and the nodes ``_failure_nodes`` builds for the
  text report. The taxonomy is decision-7's; these are its bytes.

Settings validation and prompting are later stages. The stage runner is
``crates/narthex-core/tests/help.rs``; the freshness test is
``tools/tests/test_help_fixtures.py``.

Regenerate from the repository root with::

    python -c "import sys; sys.path.insert(0, 'crates/narthex-core/tests/fixtures'); import help_fixtures; help_fixtures.write_all()"
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Literal

# The package under test, and the fixture module this one reads beside it --
# both reached from the file itself, so the module imports the same way from
# a script, from ``python -c`` and from the freshness test's loader.
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "packages" / "narthex" / "src"))

import ir_documents  # noqa: E402

from narthex import App, AppContext, Field, Secret  # noqa: E402
from narthex.core.errors import (  # noqa: E402
    Conflict,
    NarthexError,
    NotFound,
    Refused,
    StartupError,
    UsageError,
    exit_code_of,
    failure_body,
)
from narthex.output.failures import _failure_nodes  # noqa: E402
from narthex.output.help import help_context, render_help  # noqa: E402
from narthex.output.rich import RichOutput  # noqa: E402


class _Terminal:
    """A terminal of a fixed width, as the output port is bound to in a test."""

    def __init__(self, width: int) -> None:
        self._width = width

    @property
    def width(self) -> int:
        return self._width

    @property
    def color(self) -> bool:
        return False

    @property
    def unicode(self) -> bool:
        return True

    @property
    def tty(self) -> bool:
        return False


def sample() -> App[Any]:
    """An app with a command that has one of everything, and a sub-app of its own."""
    app: App[Any] = App("myapp", help="An app.\n\nMore about it.")
    child: App[Any] = App("invoice", help="Invoices.")
    app.include(child)

    @app.cmd
    def close(
        ctx: AppContext[Any],
        month: str,
        *,
        state: Literal["open", "paid"] = Field("open", help="What state"),
        tags: list[str] = Field(default_factory=list, help="Tags"),
        token: str = Field("", secret=True, help="A token"),
        force: bool = Field(False, help="Force it"),
    ) -> str:
        """Close the month.

        A longer description.
        """
        return "ok"

    @child.cmd
    def show() -> list[str]:
        """Show an invoice."""
        return []

    return app


def wrap() -> App[Any]:
    """The variadic shape: a positional that takes the rest, a negatable switch."""
    app: App[Any] = App("wrap", help="Wrap app.")

    @app.cmd
    def forward(
        args: list[str] = Field(default_factory=list, help="Every word."),
        *,
        verbose: bool = Field(False),
    ) -> None:
        """Forward every word to something else."""
        return None

    return app


def secrets() -> App[Any]:
    """Both ways an input can be secret: the Secret type, and the field flag."""
    app: App[Any] = App("vault", help="Secrets.")

    @app.cmd
    def guarded(
        typed: Secret[str] = Field("hunter2"),  # type: ignore[assignment]
        masked: Secret[str] = Secret("canary-default"),  # type: ignore[assignment]
        *,
        flagged: str = Field("", secret=True),
        bare: str = Field("plain", secret=True, help="Not typed as a secret"),
    ) -> str:
        """Guard a value."""
        return "ok"

    return app


def longwords() -> App[Any]:
    """An app whose help holds a word longer than a narrow terminal."""
    app: App[Any] = App("long", help="Long words.")

    @app.cmd
    def fetch(url: str = Field("https://example.test/a/very/long/path/that/keeps/going", help="Where")) -> str:
        """Fetch a URL from somewhere."""
        return "ok"

    return app


APPS = {"sample": sample, "wrap": wrap, "secrets": secrets, "long": longwords}
#: The node paths each app's help is pinned at, and the widths it is wrapped to.
PATHS: dict[str, list[list[str]]] = {
    "sample": [["myapp"], ["myapp", "invoice"], ["myapp", "close"], ["myapp", "invoice", "show"]],
    "wrap": [["wrap"], ["wrap", "forward"]],
    "secrets": [["vault"], ["vault", "guarded"]],
    "long": [["long"], ["long", "fetch"]],
}
WIDTHS = [40, 80, 1000]


def _dump(document: Any) -> str:
    """The manifest text: two-space JSON, one final newline (ir_documents' own writer)."""
    return ir_documents._dump(document)


def _node(app: App[Any], path: list[str]) -> Any:
    """The node at ``path`` from the app's root."""
    node = app.tree()
    for name in path[1:]:
        node = node.commands[name] if name in node.commands else node.apps[name]
    return node


def _help_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for name, build in APPS.items():
        app = build()
        for path in PATHS[name]:
            node = _node(app, path)
            rendered = render_help(node)
            wrapped = {
                str(width): RichOutput(terminal=_Terminal(width)).help(rendered) for width in WIDTHS
            }
            cases.append(
                {
                    "app": name,
                    "path": path,
                    "context": help_context(node),
                    "rendered": rendered,
                    "wrapped": wrapped,
                }
            )
    return cases


def _build(spec: dict[str, Any]) -> BaseException:
    """The exception a failure case names, built the way the case describes it."""
    kind = spec["type"]
    message = spec.get("message", "")
    hint = spec.get("hint")
    if kind == "usage":
        return UsageError(message, hint=hint)
    if kind == "refused":
        return Refused(message, hint=hint)
    if kind == "not_found":
        return NotFound(message, hint=hint)
    if kind == "conflict":
        return Conflict(message, hint=hint)
    if kind == "error":
        return NarthexError(message, hint=hint)
    if kind == "startup":
        return StartupError(list(spec["errors"]))
    if kind == "interrupt":
        return KeyboardInterrupt()
    if kind == "pipe":
        return BrokenPipeError(message)
    if kind == "system_exit":
        return SystemExit(spec["code"])
    if kind == "custom":
        # An app's own failure: a subclass that takes a status the engine does not.
        cls = type(spec["code_name"], (NarthexError,), {"exit_code": spec["exit"]})
        return cls(message, hint=hint)  # type: ignore[call-arg]
    if kind == "foreign":
        # A plain exception from a handler: the framework words it with its type name.
        cls = type(spec["code_name"], (Exception,), {})
        return cls(message)
    if kind == "caused":
        leaf = _build(spec["leaf"])
        cause = _build(spec["cause"])
        leaf.__cause__ = cause
        return leaf
    if kind == "owed":
        # The declaration-time refusal: raised when the class is declared.
        try:
            cls = type(spec["code_name"], (NarthexError,), {"exit_code": spec["exit"]})
        except TypeError as refused:
            return _Refused(str(refused))
        cls("declared")  # type: ignore[call-arg]
        raise ValueError(f"{spec['code_name']} with status {spec['exit']} was accepted")
    raise ValueError(f"unknown failure spec type {kind!r}")


FAILURE_SPECS: list[dict[str, Any]] = [
    {"label": "usage", "type": "usage", "message": "unknown option --nope"},
    {"label": "usage-hint", "type": "usage", "message": "--times needs a value", "hint": "put a number after it"},
    {"label": "refused", "type": "refused", "message": "the gate said no"},
    {"label": "not-found", "type": "not_found", "message": "no such invoice"},
    {"label": "conflict", "type": "conflict", "message": "already sent"},
    {"label": "internal", "type": "error", "message": "something broke"},
    {"label": "internal-hint", "type": "error", "message": "something broke", "hint": "try again"},
    {"label": "startup", "type": "startup", "errors": ["a handler may not take *args", "second problem"]},
    {"label": "interrupted", "type": "interrupt"},
    {"label": "closed-pipe", "type": "pipe", "message": "Broken pipe"},
    {"label": "system-exit-code", "type": "system_exit", "code": 3},
    {"label": "system-exit-none", "type": "system_exit", "code": None},
    {"label": "custom-status", "type": "custom", "code_name": "E7", "exit": 7, "message": "a timed out wait"},
    {"label": "foreign", "type": "foreign", "code_name": "ValueError", "message": "boom"},
    {"label": "caused", "type": "caused",
     "leaf": {"type": "usage", "message": "the outer refusal"},
     "cause": {"type": "foreign", "code_name": "KeyError", "message": "'x'"}},
    {"label": "owed-status", "type": "owed", "code_name": "E2", "exit": 2},
]


class _Refused(Exception):
    """A declaration-time refusal, carried so its message reaches the fixture."""


def _failure_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for spec in FAILURE_SPECS:
        exc = _build(spec)
        if isinstance(exc, _Refused):
            cases.append({"label": spec["label"], "type": spec["type"], "spec": spec,
                          "refusal": str(exc)})
            continue
        # BrokenPipe and SystemExit are printed by nobody (report returns before
        # it writes), so only their exit status is part of the contract.
        printable = spec["type"] not in {"pipe", "system_exit"}
        case: dict[str, Any] = {
            "label": spec["label"],
            "type": spec["type"],
            "spec": spec,
            "exit_code": exit_code_of(exc),
        }
        if printable:
            case["body"] = failure_body(exc)
            case["nodes"] = _failure_nodes(exc, None)
        cases.append(case)
    return cases


def _help() -> str:
    documents = {name: _dump(build().document(base=ROOT)) for name, build in APPS.items()}
    return _dump({"documents": documents, "cases": _help_cases()})


def _errors() -> str:
    return _dump({"cases": _failure_cases()})


def all() -> dict[str, str]:
    """Every file this module produces: name to fixture text."""
    return {"cases": _help()}


def errors_all() -> dict[str, str]:
    """The failure fixtures, the same shape for the freshness test."""
    return {"cases": _errors()}


def write_all() -> None:
    """Write every fixture file this module produces."""
    fixtures = Path(__file__).resolve().parent
    for kind, produced in (("help", all()), ("errors", errors_all())):
        directory = fixtures / kind
        directory.mkdir(exist_ok=True)
        for name, text in produced.items():
            (directory / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    write_all()
