"""Running the wrapped tool: what streams through, and what the wrapper says itself.

A wrapper does three things and nothing else:

1. find the tool -- and say where it looked, when it cannot;
2. run it with the words it was given, its streams the wrapper's own;
3. end with the tool's exit status, not its own idea of failure.

The third is the one that is easy to get wrong. A wrapper that reports "1" for
every failure hides the difference between a tool that found nothing (``grep``
exits 1) and one that could not run at all (``grep`` exits 2). ``SystemExit``
carries the code through untouched, and the engine prints nothing around it.

The second is why nothing here is captured. A tool draws a progress bar, asks a
question, or writes a gigabyte; a wrapper that collected its output and printed it
afterwards would lose all three -- and would have to say what it saw with no idea
whether a person or a pipe was watching. So the tool inherits the wrapper's own
streams, byte for byte, and the wrapper adds only lines of its own -- on stderr,
where a pipe does not see them.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import IO, TYPE_CHECKING

from narthex import NotFound

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True)
class Ran:
    """What the tool did: how it was named, and what it exited with."""

    command: str
    exit_code: int


def find(name: str) -> str:
    """The path of ``name`` on ``PATH``, or a ``NotFound`` that says how to point at one."""
    found = shutil.which(name)
    if found is None:
        raise NotFound(
            f"there is no {name!r} on PATH",
            hint="install it, or set DOCKERISH_TOOL to the binary you meant",
        )
    return found


def run_tool(
    executable: str,
    args: Sequence[str],
    *,
    out: IO[str] | None = None,
    err: IO[str] | None = None,
    stdin: IO[str] | None = None,
) -> Ran:
    """Run ``executable`` with ``args``, its streams attached to ``out``, ``err`` and ``stdin``.

    ``None`` -- the default -- is "the same place this process has": a terminal
    stays a terminal, a pipe stays a pipe, and the tool's output is live. A caller
    with a buffer to write to passes it instead, which is what a test does.

    ``Ran.command`` repeats the tool as it was named -- ``docker``, or the path
    ``DOCKERISH_TOOL`` gave -- so what a dry run says and what a real run says are
    the same words.
    """
    shown = " ".join([executable, *args]).rstrip()
    # The tool runs in the wrapper's own working directory and environment, which is
    # what "wrapped" means: `dockerish run build .` must see the "." the user meant.
    if _inheritable(out) and _inheritable(err) and _inheritable(stdin):
        # The ordinary case: the tool writes where this process writes, live.
        completed = subprocess.run([executable, *args], stdin=stdin, stdout=out, stderr=err, check=False)  # noqa: S603
        return Ran(command=shown, exit_code=_status(completed.returncode))

    # A buffer of a caller's own -- a test's -- cannot be given to a child process,
    # which needs a file descriptor. What it holds is handed to the child, and what
    # the child says is read back and written into it.
    if _inheritable(stdin):
        fed = None
    elif stdin is not None:
        fed = stdin.read()
    else:
        fed = ""
    pipes = subprocess.run([executable, *args], input=fed, capture_output=True, text=True, check=False)  # noqa: S603
    _write(out, pipes.stdout)
    _write(err, pipes.stderr)
    return Ran(command=shown, exit_code=_status(pipes.returncode))


def _inheritable(stream: IO[str] | None) -> bool:
    """True when a child process can be given ``stream``: it is ``None``, or a real one with a descriptor."""
    if stream is None:
        return True
    try:
        stream.fileno()
    except (AttributeError, OSError, ValueError):
        return False
    return True


def _write(stream: IO[str] | None, text: str) -> None:
    """Write ``text`` into ``stream`` when there is one, and flush: a caller's buffer is the caller's."""
    if stream is None or not text:
        return
    stream.write(text)
    stream.flush()


def exit_like(status: int) -> None:
    """End this process with ``status``, printing nothing: the tool has already said what it wanted."""
    raise SystemExit(status)


def _status(completed: int) -> int:
    """The tool's exit status as the shell would report it: a signalled tool is 128 + the signal."""
    return completed if completed >= 0 else 128 - completed
