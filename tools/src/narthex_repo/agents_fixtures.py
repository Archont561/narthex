"""The agent surface's pinned fixtures, produced by the reference (task-96).

Both faces answer three questions from one declaration: what a tool is
(``tools/list``), what an author reads (the skill document), and the
declaration itself (the IR document). The reference answers all three here, so
the Rust face's parity is a byte comparison against these files rather than a
reading of two implementations.

Regenerate with ``crossgrain run agents-fixtures``; ``tools/tests`` fails when
the committed files and the reference disagree.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from narthex import Agent, App, CommandGroup, Field, Settings
from narthex.agents.exposure import exposed, walk
from narthex.agents.tool import tool_definition

if TYPE_CHECKING:
    from collections.abc import Sequence

#: Where the fixtures live, next to the invoice script's own directory.
ROOT = Path(__file__).resolve().parents[3] / "conformance" / "agents"

#: The names the fixture writes, and what each one holds.
NAMES = ("surface.json", "tools.json", "skill.md")


@dataclass(frozen=True)
class Prefs:
    """The settings of the fixture app: one secret, one plain, one flag."""

    token: str = field(default="", metadata={"secret": True, "help": "API token"})
    region: str = field(default="eu", metadata={"help": "Where the work runs"})
    verbose: bool = False


def greet(name: str, times: int = Field(1, help="How often")) -> str:
    """Say hello.

    A longer description.
    """
    return " ".join([f"Hello {name}"] * times)


def bare() -> str:
    # No docstring, on purpose: a command with no summary at all.
    return "bare"


def deploy(
    target: Literal["dev", "prod"] = Field(help="Where to deploy"),
    token: str = Field("", secret=True, help="The token"),
) -> str:
    """Deploy it."""
    return f"deployed to {target}"


def count(n: int, tags: list[str] = Field(default_factory=list, help="Tags to attach")) -> int:
    """Count things."""
    return n


def summary() -> str:
    """Summarise the report."""
    return "summary"


def forced() -> str:
    """Force the report."""
    return "forced"


def wipe() -> str:
    """Delete everything."""
    return "deleted"


def app() -> App[Any]:
    """The app the fixtures describe: groups, opt-outs, an opt-in, a secret, an enum and settings."""
    root: App[Any] = App("demo", help="A demo app.", agent=Agent(), settings=Settings(Prefs))
    root.cmd(name="greet")(greet)
    root.cmd(name="bare")(bare)
    root.cmd(name="deploy")(deploy)
    root.cmd(name="count")(count)
    # A group that is hidden, and a command inside it that opts back in.
    report: CommandGroup[Any] = CommandGroup("report", mcp=False)
    report.cmd(name="summary")(summary)
    report.cmd(name="forced", mcp=True)(forced)
    root.include(report)
    # A group that is hidden with nothing opted back in.
    admin: CommandGroup[Any] = CommandGroup("admin", mcp=False)
    admin.cmd(name="wipe")(wipe)
    root.include(admin)
    return root


def tools(root: App[Any] | None = None) -> list[dict[str, Any]]:
    """``tools/list``, in the order the tree declares the tools."""
    declared = app() if root is None else root
    agent = declared.agent
    if agent is None:  # pragma: no cover - the fixture app declares one
        raise RuntimeError("agents-fixtures: the fixture app declares no agent")
    return [tool_definition(node) for node in walk(declared.tree()) if exposed(node, agent)]


#: The keys that say where a declaration is written rather than what it says.
#: A fixture that moved with every edit of this file would fail for a reason
#: that is not a difference.
LOCATIONS = ("file", "line", "source")

#: This module, under the name it has when the fixtures are regenerated: running
#: the file as ``__main__`` and importing it must write the same bytes.
MODULE = __name__ if __name__ != "__main__" else "narthex_repo.agents_fixtures"


def _without_provenance(value: Any) -> Any:
    """The document with the keys that say *where* a declaration is written removed.

    The projection reads declarations, not locations, and the reader still needs
    ``module``; the one it gets is this module's, whichever way it was loaded.
    """
    if isinstance(value, dict):
        return {
            key: ("narthex_repo.agents_fixtures" if key == "module" and item == "__main__" else _without_provenance(item))
            for key, item in value.items()
            if key not in LOCATIONS
        }
    if isinstance(value, list):
        return [_without_provenance(item) for item in value]
    return value


def documents() -> dict[str, str]:
    """Every fixture file, as the reference writes it now."""
    root = app()
    agent = root.agent
    if agent is None:  # pragma: no cover - the fixture app declares one
        raise RuntimeError("agents-fixtures: the fixture app declares no agent")
    return {
        "surface.json": json.dumps(_without_provenance(root.document()), indent=2, ensure_ascii=False) + "\n",
        "tools.json": json.dumps(tools(root), indent=2, ensure_ascii=False) + "\n",
        "skill.md": agent.skill(root),
    }


def write(directory: Path = ROOT) -> Sequence[Path]:
    """Write every fixture file, and answer the paths written."""
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in documents().items():
        path = directory / name
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def main(argv: Sequence[str] | None = None) -> int:
    """Write the fixtures, or with ``--check`` say whether the committed ones agree."""
    args = list(sys.argv[1:] if argv is None else argv)
    checking = "--check" in args
    unknown = [flag for flag in args if flag != "--check"]
    if unknown:
        print(f"agents-fixtures: unknown argument {unknown[0]!r}", file=sys.stderr)
        return 2
    now = documents()
    if checking:
        stale = [name for name, text in now.items() if not (ROOT / name).is_file() or (ROOT / name).read_text(encoding="utf-8") != text]
        if stale:
            print(
                "agents-fixtures: the reference no longer produces " + ", ".join(sorted(stale)) + "; run `crossgrain run agents-fixtures`",
                file=sys.stderr,
            )
            return 1
        print(f"agents-fixtures: {len(now)} fixture(s) match the reference")
        return 0
    for path in write():
        print(path.relative_to(ROOT.parents[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
