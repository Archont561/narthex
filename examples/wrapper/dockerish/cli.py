"""The wrapper app: a thin skin over one other command line.

    dockerish run ps -a            # hands "ps -a" to the tool, exits with its status
    dockerish run ps -a | wc -l    # the tool's output, live, none of the wrapper's
    dockerish --dry-run run ps -a  # says what it would run, runs nothing
    dockerish which                # where the tool is

The interesting command is ``run``. ``args: list[str]`` as a positional takes every
word left on the line, and it can never be missing -- no words is an empty list, not
an error, because "run the tool with no arguments" is a sensible request. Once the
first word is in, every word after it is the tool's: a wrapper does not know its
tool's flags, so it does not get to judge them.

Note what ``run`` returns: ``None``. A wrapper's output *is* the tool's output, so
the framework has nothing of its own to render. Returning a record here would print
the tool's words and then a table about them.
"""

from __future__ import annotations

import os
import sys
from typing import IO, Any

from narthex import App, AppContext, Argument, Depends, Option, get_host
from narthex.runtime.ports import Host  # noqa: TC001  # Depends(get_streams) resolves this annotation at runtime

from .tool import Ran, exit_like, find, run_tool

#: The tool this app wraps, unless DOCKERISH_TOOL names another.
DEFAULT_TOOL = "docker"


def get_tool() -> str:
    """The name of the tool to wrap, from the environment or the default."""
    return os.environ.get("DOCKERISH_TOOL", DEFAULT_TOOL)


app: App[Any] = App("dockerish", help="A thin wrapper around another command line.")


def _attached(stream: IO[str]) -> IO[str] | None:
    """``stream`` if a caller is watching it, else ``None``, which leaves the tool this process's own.

    This is the whole of "streaming, but testable". A command line's stdout is the
    process's stdout: handing it on as a buffer of the same thing would work, but
    handing ``None`` lets the tool *inherit* it -- so a progress bar drawn on a
    terminal stays a progress bar, and a pipe stays a pipe. A test's stdout is not
    the process's, so that one is passed as it is, and read back.
    """
    return None if stream is sys.stdout or stream is sys.stderr or stream is sys.stdin else stream


def get_streams(host: Host = Depends(get_host)) -> tuple[IO[str] | None, IO[str] | None, IO[str] | None]:
    """``(out, err, stdin)`` for the wrapped tool: inherited when they are the process's own."""
    return _attached(host.stdout or host.stderr), _attached(host.stderr), _attached(host.stdin)


@app.cmd
def run(
    ctx: AppContext[Any],
    args: list[str] = Argument(help="Every word after this one, passed to the tool unchanged."),
    *,
    tool: str = Depends(get_tool),
    streams: tuple[IO[str] | None, IO[str] | None, IO[str] | None] = Depends(get_streams),
    quiet: bool = Option(False, help="Do not say which command is being run."),
) -> None:
    """Run the wrapped tool with every word after this one.

    The words are passed on unchanged, and so are the streams: the tool's stdout
    is this process's stdout, so ``dockerish run ps | wc -l`` counts the tool's
    lines and nothing else. The wrapper's own line goes to stderr.
    """
    executable = find(tool)
    shown = " ".join([tool, *args]).rstrip()
    out, err, stdin = streams

    with ctx.dry_run() as plan:

        @plan.step("run {shown}")
        def step(shown: str) -> Ran:
            return run_tool(executable, args, out=out, err=err, stdin=stdin)

        ran = step(shown)

    if ran is None:  # a dry run: the block has said "would run ..." and nothing ran
        return

    if not quiet:
        # A line for a person, on stderr: a pipe carries the tool's output and nothing else.
        ctx.console.print(f"$ {shown}")
    if ran.exit_code != 0:
        exit_like(ran.exit_code)


@app.cmd
def which(*, tool: str = Depends(get_tool)) -> dict[str, str]:
    """Where the wrapped tool is, or why it cannot be found."""
    return {"tool": tool, "path": find(tool)}


@app.cmd
def version(*, tool: str = Depends(get_tool), streams: tuple[IO[str] | None, IO[str] | None, IO[str] | None] = Depends(get_streams)) -> None:
    """Ask the wrapped tool for its version and let it say so itself."""
    executable = find(tool)
    out, err, _ = streams
    run_tool(executable, ["--version"], out=out, err=err)


def main() -> None:
    """The ``dockerish`` console script."""
    app.run()
