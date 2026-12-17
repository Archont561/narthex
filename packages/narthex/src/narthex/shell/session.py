"""The interactive session of ``<app> shell``: one command line per line, until ``exit``.

Each line is run as its own invocation, so it gets the same parsing, prompts,
hooks, dependencies and output as a command typed on the command line.

With a terminal on stdin the session shows ``<app>> ``, written to stderr so
that stdout stays free for records. With a terminal on stdout as well, lines
are read with ``input()``: arrow keys walk the history of the session and TAB
completes from the command tree. Without a terminal on stdin the lines are
piped in and run as a script, with no prompt.

The session runs on the event loop of the command that started it, which is
why each line goes through ``App.ainvoke``.
"""

from __future__ import annotations

import shlex
import signal
import sys
from contextlib import contextmanager
from importlib.util import find_spec
from typing import TYPE_CHECKING, Any, TextIO

from ..runtime.host import TerminalHost
from ..utils import isatty

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..runtime.ports import Host


def complete_word(root: App[Any], line: str, text: str, *, host: Host, env: Mapping[str, str], cwd: Path) -> list[tuple[str, str]]:
    """The candidates for ``text``, the word being typed at the end of ``line``."""
    before = line[: len(line) - len(text)] if text else line
    try:
        words = shlex.split(before)
    except ValueError:
        words = before.split()
    return root.shell.complete(root, [*words, text], host=host, env=env, cwd=cwd).candidates


@contextmanager
def _interruptible() -> Generator[None, None, None]:
    """Make Ctrl-C raise ``KeyboardInterrupt`` while a line is read.

    The event loop of the command that started the session turns the first
    Ctrl-C into the cancellation of its own task, which a blocking read does
    not notice until it returns: the read would go on waiting for a line.
    """
    try:
        previous: Any = signal.signal(signal.SIGINT, signal.default_int_handler)
    except (ValueError, OSError):  # not the main thread
        previous = None
    try:
        yield
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)


def _echo_off() -> bool:
    """True when the terminal has been told not to show what is typed (a secret prompt)."""
    try:
        import termios

        return not termios.tcgetattr(sys.stdin.fileno())[3] & termios.ECHO
    except Exception:
        return False


class _InputLines:
    """What the prompts of a command inside the session read from: ``input()``, as the session does.

    An answer is edited like a command line, but TAB does nothing in it, and
    a secret answer is read without ``readline`` so that it stays hidden.
    """

    def __init__(self, stderr: TextIO) -> None:
        self._stderr = stderr

    def readline(self) -> str:
        with _interruptible():
            if _echo_off():
                return sys.stdin.readline()
            import readline

            completer = readline.get_completer()
            readline.set_completer(None)
            try:
                return input()
            except EOFError:
                return ""
            except KeyboardInterrupt:
                self._stderr.write("\n")  # the question stays on the line it was asked on
                self._stderr.flush()
                raise
            finally:
                readline.set_completer(completer)

    def fileno(self) -> int:
        return sys.stdin.fileno()


def _line_editing(stdin: TextIO, stdout: TextIO) -> bool:
    """True when lines are read with ``input()``: readline is there, and stdin and stdout are terminals."""
    if stdin is not sys.stdin or not isatty(stdin) or not isatty(stdout):
        return False
    return find_spec("readline") is not None


def _readline_completion(root: App[Any], prompt: str, *, host: Host, env: Mapping[str, str], cwd: Path) -> None:
    """Make TAB complete from the command tree, with the description beside each candidate."""
    import readline

    found: list[tuple[str, str]] = []

    def complete(text: str, state: int) -> str | None:
        if state == 0:
            found[:] = complete_word(root, readline.get_line_buffer()[: readline.get_endidx()], text, host=host, env=env, cwd=cwd)
        return found[state][0] if state < len(found) else None

    def display(substitution: str, matches: Sequence[str], *rest: int) -> None:
        """One candidate per line with its description, then the line being edited again.

        ``rest`` is what the Python version passes besides. Readline leaves the
        screen as the hook leaves it, and ``readline.redisplay()`` only redraws
        what changed in the line, so the prompt and the line are written here.
        """
        shown = dict(found)
        width = max((len(match) for match in matches), default=0) + 2
        for match in matches:
            print(f"{match.ljust(width)}{shown.get(match, '')}".rstrip())
        print(f"{prompt}{readline.get_line_buffer()}", end="", flush=True)

    readline.parse_and_bind("TAB: complete")
    readline.set_completer_delims(" \t\n")
    readline.set_completer(complete)
    readline.set_completion_display_matches_hook(display)


def _read(stdin: TextIO, stderr: TextIO, prompt: str, editing: bool) -> str | None:
    """One line from the user, or ``None`` at the end of input."""
    with _interruptible():
        if editing:
            try:
                return input(prompt)
            except EOFError:
                return None
        if prompt:
            stderr.write(prompt)
            stderr.flush()
        line = stdin.readline()
    return None if line == "" else line


async def session(
    root: App[Any],
    *,
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    interactive: bool,
    env: Mapping[str, str],
    cwd: Path,
) -> None:
    """Read command lines and run them until ``exit``, ``quit`` or the end of input."""
    tree = root.tree()
    leaves = {"exit", "quit"} - {*tree.commands, *tree.apps}
    editing = _line_editing(stdin, stdout)
    prompt = f"{root.name}> " if isatty(stdin) else ""
    if editing:
        # TAB asks the shell service, as the scripts do; the session's streams are the host it answers on.
        _readline_completion(
            root,
            prompt,
            host=TerminalHost(stdin=stdin, stdout=stdout, stderr=stderr, env=env, interactive=interactive),
            env=env,
            cwd=cwd,
        )
    reader: Any = _InputLines(stderr) if editing else stdin
    terminal = isatty(stdin)
    while True:
        try:
            line = _read(stdin, stderr, prompt, editing)
        except KeyboardInterrupt:
            if not terminal:
                raise  # Ctrl-C stops a script; at a prompt it only drops the line
            stderr.write("\n")
            stderr.flush()
            continue
        if line is None:
            break
        try:
            argv = shlex.split(line)
        except ValueError as exc:
            stderr.write(f"{root.name}: {exc}\n")
            stderr.flush()
            continue
        if not argv:
            continue
        if argv[0] in leaves:
            break
        # Ctrl-C while a command runs stops that command, not the session:
        # the engine reports the interruption and hands back a code.
        await root.ainvoke(argv, stdout=stdout, stderr=stderr, stdin=reader, env=env, cwd=cwd, interactive=interactive)
