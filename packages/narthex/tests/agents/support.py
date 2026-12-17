"""What the tests of the agents share: the commands an app may expose, and the app that declares them.

A feature says which of these commands an app declares, and what each of them
says about agents; ``declare`` builds that from the rows of a table.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from narthex import Agent, App, AppContext, CommandGroup, Field, NarthexError

if TYPE_CHECKING:
    from collections.abc import Callable

Ctx = AppContext[Any]


def greet(name: str, times: int = Field(1, help="How often")) -> str:
    """Say hello.

    A longer description.
    """
    return " ".join([f"Hello {name}"] * times)


def bare() -> str:
    # No docstring, on purpose: a command with no summary.
    return "bare"


def secret() -> str:
    """Tell a secret."""
    return "secret"


def work() -> str:
    """Do the work."""
    return "done"


def total() -> int:
    """Add up the invoices."""
    return 42


def summary() -> str:
    """Summarise the report."""
    return "summary"


def forced() -> str:
    """Force the report."""
    return "forced"


def login(password: str = Field(secret=True, help="The password")) -> str:
    """Log in."""
    return "logged in"


def many(ctx: Ctx) -> None:
    """Write two records."""
    ctx.output(1)
    ctx.output(2)


def quiet() -> None:
    """Write nothing."""


def plan(ctx: Ctx) -> str:
    """Do it in steps."""
    with ctx.dry_run() as steps:

        @steps.step("do it")
        def do() -> None:
            """The step."""

        do()
    return "done"


def fail() -> str:
    """Refuse."""
    raise NarthexError("not today", hint="try tomorrow")


def chatty(ctx: Ctx) -> str:
    """Say what it is doing."""
    ctx.console.print("working on it")
    return "done"


async def files(ctx: Ctx) -> str:
    """Download the files."""
    with ctx.progress("files", total=2) as bar:
        # Space updates beyond the server's 100 ms throttle so the client observes each one.
        await asyncio.sleep(0.2)
        bar.label("copying")
        bar.advance()
        await asyncio.sleep(0.2)
        bar.advance()
    return "downloaded"


def month(text: str) -> int:
    """A month as its number: the last part of ``2026-12``, or ``12``."""
    return int(text.rpartition("-")[2])


def deploy(
    target: Literal["dev", "prod"] = Field(help="Where to deploy"),
    token: str = Field("", secret=True, help="The token"),
) -> str:
    """Deploy the app."""
    return f"deployed to {target}"


def schedule(
    when: int = Field(convert=month, help="The month"),
    tags: list[str] = Field(convert=str.strip, help="Tags"),
) -> str:
    """Schedule the job."""
    return f"scheduled for {when} with {tags}"


def wipe(ctx: Ctx) -> str:
    """Delete everything."""
    ctx.confirm("Delete everything?")
    return "deleted"


@dataclass
class Model:
    """The settings of the app."""

    token: str = Field("", secret=True, help="API token")


#: The commands a feature may name, by the name it gives them. ``report_summary`` is ``summary`` under another
#: name: a command whose name has an underscore in it, so that it and ``report summary`` would be one tool.
COMMANDS: dict[str, Callable[..., Any]] = {
    "bare": bare,
    "chatty": chatty,
    "deploy": deploy,
    "fail": fail,
    "files": files,
    "forced": forced,
    "greet": greet,
    "login": login,
    "many": many,
    "plan": plan,
    "quiet": quiet,
    "report_summary": summary,
    "schedule": schedule,
    "secret": secret,
    "summary": summary,
    "total": total,
    "wipe": wipe,
    "work": work,
}


def _group_at(app: CommandGroup[Any], groups: dict[str, CommandGroup[Any]], parents: list[str]) -> CommandGroup[Any]:
    """The group at ``parents``, mounted under the app when no row declared it."""
    if not parents:
        return app
    path = " ".join(parents)
    if path not in groups:
        *outer, name = parents
        groups[path] = CommandGroup(name)
        _group_at(app, groups, outer).include(groups[path])
    return groups[path]


def declare(app: CommandGroup[Any], rows: list[list[str]]) -> None:
    """Declare what a table lists: one path per row, and what the path says about agents.

    A path whose last word names a command declares that command under the
    group the words before it name; any other path declares a group. The second
    column is ``mcp``: ``true``, ``false``, or nothing, which leaves it to
    whatever is further out.
    """
    groups: dict[str, CommandGroup[Any]] = {}
    for path, *rest in rows:
        mcp = None if not rest or rest[0] == "" else rest[0] == "true"
        *parents, name = path.split()
        handler = COMMANDS.get(name)
        if handler is None:
            groups[path] = CommandGroup(name, mcp=mcp)
            _group_at(app, groups, parents).include(groups[path])
        else:
            _group_at(app, groups, parents).cmd(name=name, mcp=mcp)(handler)


def demo() -> App[Any]:
    """The app that declares every command above: the one a client process asks for its tools."""
    app: App[Any] = App("demo", help="A demo app.", agent=Agent())
    declare(
        app,
        [
            ["greet"],
            ["bare"],
            ["work"],
            ["many"],
            ["quiet"],
            ["plan"],
            ["fail"],
            ["chatty"],
            ["files"],
            ["deploy"],
            ["schedule"],
            ["wipe"],
            ["secret", "false"],
            ["invoice total"],
            ["report", "false"],
            ["report summary"],
            ["report forced", "true"],
        ],
    )
    return app
