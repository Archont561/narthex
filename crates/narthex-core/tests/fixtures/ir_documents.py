"""The IR fixtures narthex-core round-trips, written by the Python reference.

Every byte under ``documents/`` and ``refusals/`` comes from narthex's own
writer -- ``json.dumps(document, indent=2, ensure_ascii=False)`` with one final
newline, the manifest form (``narthex_tools.services.manifest``). The Rust
side reads each document and must write the same bytes back; ``refusals/``
holds documents the reader must refuse, paired with the exact message.

Regenerate from the repository root with::

    python -c "import sys; sys.path.insert(0, 'crates/narthex-core/tests/fixtures'); import ir_documents; ir_documents.write_all()"

``tools/tests/test_ir_fixtures.py`` runs ``documents()`` and ``refusals()``
in CI and compares them to the committed files, so a change to the Python
writer is either a regeneration or a failing test -- the fixtures are checked
against the code they describe, not merely kept.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "packages" / "narthex" / "src"))

from narthex import (  # noqa: E402
    App,
    AppContext,
    Argument,
    CommandGroup,
    Depends,
    Field,
    Option,
    Outcome,
    Settings,
)
from narthex.core import serialize  # noqa: E402

#: The repository root: ``file`` in every descriptor is relative to it.
ROOT = Path(__file__).resolve().parents[4]

Ctx = AppContext[Any]


@dataclass
class Address:
    """A model one level down, so ``Invoice`` has a closure to carry."""

    street: str


@dataclass
class Invoice:
    """A model a command returns."""

    number: int
    customer: str
    address: Address | None = None


@dataclass
class Node:
    """A model that contains itself: the one refusal ``$defs`` reports."""

    children: list[Node]


@dataclass
class Prefs:
    """The settings model of the root app."""

    debug: bool = Field(False, help="Verbose logging")
    token: str = Field("", secret=True)


def get_db(ctx: Ctx) -> str:
    """A cached dependency."""
    return "db"


def get_fresh(ctx: Ctx) -> str:
    """A dependency asked for anew each time."""
    return "fresh"


def demo() -> App[Any]:
    """The app every shape appears in: settings, hooks, renderers, all input kinds."""
    app: App[Any] = App("demo", help="Demo app.", mcp=True, settings=Settings(Prefs))

    @app.before
    def note(ctx: Ctx) -> None:
        """Say nothing."""

    @app.after
    def done(ctx: Ctx, outcome: Outcome) -> None:
        """Say nothing after."""

    @app.renderer(Invoice)
    def invoice(ctx: Ctx, value: Invoice) -> str:
        """Render an invoice."""
        return str(value.number)

    @app.cmd
    def greet(
        ctx: Ctx,
        who: str = Field("world", help="Who to greet"),
        times: int = Option(2, help="How many"),
        loud: bool = Option(False, help="Shout"),
        mode: Literal["a", "b"] = Option("a", help="Which mode"),
        month: str = Argument(help="The month"),
        token: str = Option("", secret=True, help="API token"),
        endpoint: str = Option("https://example.test", env="DEMO_URL", prompt="Endpoint?"),
        step: int = 3,
        db: str = Depends(get_db),
        fresh: str = Depends(get_fresh, use_cache=False),
    ) -> Invoice:
        """Greet someone.

        A longer description.
        """
        return Invoice(1, who)

    @app.cmd("say-hi")
    def hi(ctx: Ctx) -> str:
        """Say hi under a mounted name."""
        return "hi"

    @app.cmd
    def count() -> int:
        """Count."""
        return 0

    @app.cmd
    def nothing() -> None:
        """Nothing."""

    @app.cmd(mcp=False)
    def hidden(ctx: Ctx) -> str:
        """Not for agents."""
        return "hidden"

    tools: CommandGroup[Ctx] = CommandGroup("tools", help="Things.")

    @tools.cmd
    def shell(ctx: Ctx, args: list[str] = Argument(help="Words")) -> str:
        """Take every word left on the line."""
        return " ".join(args)

    @tools.cmd("")
    def tools_root(ctx: Ctx) -> str:
        """The group's own command."""
        return "tools"

    @tools.before
    def check(ctx: Ctx) -> None:
        """Check."""

    @tools.renderer(dict[str, Any])
    def mapping(ctx: Ctx, value: dict[str, Any]) -> str:
        """A mapping as text."""
        return str(value)

    app.include(tools, name="util")

    inner: App[Any] = App("inner", help="A nested app.")

    @inner.cmd
    def deep(ctx: Ctx, n: int = Option(1)) -> str:
        """Deep."""
        return str(n)

    app.include(inner)

    return app


def trees() -> App[Any]:
    """An app whose document carries problems *and* a tree: one return it cannot model."""
    app: App[Any] = App("trees")

    @app.cmd
    def tree() -> Node:
        """A tree."""
        return Node([])

    @app.cmd
    def invoice() -> Invoice:
        """One."""
        return Invoice(1, "a")

    return app


def broken() -> App[Any]:
    """An app that does not build: its document is its problems, with no tree."""
    app: App[Any] = App("broken")

    @app.cmd
    def bad(*args: str) -> None:
        """Take anything."""

    return app


def plain_group() -> CommandGroup[Ctx]:
    """A group document: the root has no ``settings`` key at all."""
    group: CommandGroup[Ctx] = CommandGroup("tools", help="Things to do.")

    @group.cmd
    def hello(ctx: Ctx, who: str = Field("world", help="Who to greet")) -> str:
        """Say hello."""
        return who

    return group


def _dump(document: dict[str, Any]) -> str:
    """The manifest text of ``document``: two-space JSON, one final newline."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def documents() -> dict[str, str]:
    """The round-trip fixtures: name to manifest text, all written by narthex."""
    return {
        "demo": _dump(demo().document(base=ROOT)),
        "demo-source": _dump(demo().document(base=ROOT, source=True)),
        "trees": _dump(trees().document(base=ROOT)),
        "broken": _dump(broken().document(base=ROOT)),
        "group": _dump(serialize.tree(plain_group(), base=ROOT)),
    }


def refusals() -> dict[str, str]:
    """The refusal fixtures: name to ``{"document": ..., "error": ...}``.

    Each document is the demo document with exactly one defect.  The expected
    message comes from the explicitly strict Python schema validator; the Rust
    stage test must produce that same message for the same document.
    """
    base = demo().document(base=ROOT)
    refusals: dict[str, str] = {
        "missing-version": _envelope({"kind": "group", "name": "x", "problems": []}),
        "version-two": _envelope({**base, "ir": 2}),
        "version-true": _envelope({**base, "ir": True}),
        "version-string": _envelope({**base, "ir": "1"}),
        "version-null": _envelope({**base, "ir": None}),
        "version-zero": _envelope({**base, "ir": 0}),
        "version-quote": _envelope({"ir": "it's"}),
        "version-unicode": _envelope({"ir": "\u200b"}),
        "version-float": _envelope({"ir": 1.0}),
        "nullable-mcp": _envelope({"ir": 1, "kind": "group", "name": "x", "problems": [], "help": "", "mcp": 1}),
        "nullable-module": _envelope(
            {
                "ir": 1,
                "kind": "group",
                "name": "x",
                "problems": [],
                "help": "",
                "mcp": None,
                "hooks": [],
                "renderers": [],
                "command": {
                    "kind": "command",
                    "name": "x",
                    "summary": "",
                    "description": "",
                    "returns": {"kind": "return", "type": None, "qualnames": []},
                    "mcp": None,
                    "builtin": False,
                    "context": False,
                    "params": [],
                    "depends": [],
                    "module": 1,
                },
            }
        ),
        "unknown-root": _envelope({**base, "param": []}),
        "unknown-input": _envelope(_mutate(base, ("commands", 0, "command", "params", 0), "typee", "int")),
        "missing-input-type": _envelope(_remove(base, ("commands", 0, "command", "params", 0), "type")),
        "commands-not-array": _envelope({**base, "commands": 5}),
        "defs-at-depth": _envelope(_mutate(base, ("apps", 0), "$defs", {})),
        "partial-node": _envelope(_remove(base, (), "hooks")),
    }
    return {name: text for name, text in refusals.items()}


def _envelope(document: Any) -> str:
    """The refusal fixture, with the Python validator's exact message."""
    try:
        serialize.validate_document(document)
    except serialize.NarthexError as exc:
        error = str(exc)
    else:
        raise AssertionError("the refusal fixture was accepted by the Python schema validator")
    return _dump({"document": document, "error": error})


def _at(document: Any, path: tuple[Any, ...]) -> Any:
    """The entry ``path`` names inside ``document``."""
    here = document
    for step in path:
        here = here[step]
    return here


def _mutate(document: dict[str, Any], path: tuple[Any, ...], key: str, value: Any) -> dict[str, Any]:
    """A copy of ``document`` with ``key`` set to ``value`` at ``path``."""
    copy = json.loads(json.dumps(document))
    _at(copy, path)[key] = value
    return copy


def _remove(document: dict[str, Any], path: tuple[Any, ...], key: str) -> dict[str, Any]:
    """A copy of ``document`` without ``key`` at ``path``."""
    copy = json.loads(json.dumps(document))
    del _at(copy, path)[key]
    return copy


def write_all() -> None:
    """Write every fixture file this module produces."""
    fixtures = Path(__file__).resolve().parent
    for name, text in documents().items():
        (fixtures / "documents" / f"{name}.json").write_text(text, encoding="utf-8")
    for name, text in refusals().items():
        (fixtures / "refusals" / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    write_all()
