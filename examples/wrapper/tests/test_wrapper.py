"""The wrapper example: what a passthrough must get right.

Run with ``PYTHONPATH=. python -m pytest examples/wrapper`` from the project root.
"""

from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import pytest
from dockerish import cli, tool

from narthex.testing import run

#: A stand-in tool: says what it was given on stdout, complains on stderr, exits as told.
FAKE = """\
import os, sys
sys.stdout.write("out:" + " ".join(sys.argv[1:]) + "\\n")
sys.stdout.flush()
sys.stderr.write("err:" + " ".join(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
"""


def fake(name: str, body: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """An executable of Python called ``name``, running ``body``."""
    script = tmp_path / name
    script.write_text(f"#!{sys.executable}\n{body}")
    script.chmod(0o755)
    monkeypatch.setenv("DOCKERISH_TOOL", str(script))
    return str(script)


def exiter(name: str, status: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A Python executable called ``name`` that prints one line to each stream and exits ``status``."""
    return fake(name, f'import sys\nprint("from-{name}")\nprint("err-{name}", file=sys.stderr)\nsys.exit({status})\n', tmp_path, monkeypatch)


class TestWhatReachesTheTool:
    """Every word after ``run`` is the tool's, unchanged and in order."""

    def test_words_arrive_in_order(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run", "a", "b", "c").out == "out:a b c\n"

    def test_no_words_is_an_empty_argument_list(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run").out == "out:\n"

    def test_an_option_the_wrapper_does_not_declare_is_a_word_once_the_line_has_begun(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The tool's flags are the tool's: a wrapper cannot declare them all."""
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run", "ps", "-a", "--format", "json").out == "out:ps -a --format json\n"

    def test_before_the_line_has_begun_an_option_is_the_wrappers_own(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        result = run(cli.app, "run", "-x")
        assert result.code == 2
        assert result.out == ""

    def test_after_a_double_dash_options_belong_to_the_tool(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run", "--", "-x", "--tag=3").out == "out:-x --tag=3\n"

    @pytest.mark.parametrize("word", ["-5", "-2", "-0.5"])
    def test_negative_numbers_are_words(self, word: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run", word).out == f"out:{word}\n"

    def test_the_frameworks_own_flags_still_mean_what_they_mean(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """``--json`` has no other spelling, so a variadic can never take it away."""
        fake("faketool", FAKE, tmp_path, monkeypatch)
        result = run(cli.app, "--json", "run", "ps", "-a")
        assert result.code == 0
        assert result.records == []  # run renders nothing; the tool's words are the output


class TestTheExitStatus:
    """The tool's verdict is the wrapper's verdict: a different number, a different meaning."""

    @pytest.mark.parametrize("status", [0, 1, 2, 7, 42])
    def test_the_status_is_the_tools_own(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int) -> None:
        exiter("t", status, tmp_path, monkeypatch)
        assert run(cli.app, "run", "a").code == status

    def test_an_error_status_prints_nothing_of_its_own(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        exiter("t", 7, tmp_path, monkeypatch)
        result = run(cli.app, "run", "a")
        assert result.code == 7
        # no framework error report: the tool already said what it wanted
        assert "error:" not in result.err.lower()
        assert "hint:" not in result.err.lower()


class TestTheStreams:
    """The tool's stdout is this process's stdout, so a pipe sees the tool's bytes and nothing else."""

    def test_stdout_carries_only_the_tools_words(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "run", "a").out == "out:a\n"

    def test_the_tools_errors_stay_the_tools(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        assert "err:a" in run(cli.app, "run", "a").err

    def test_the_line_for_a_human_goes_to_stderr(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        result = run(cli.app, "run", "a")
        assert "$ " in result.err
        assert "$ " not in result.out

    def test_quiet_drops_the_line_but_not_the_output(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        result = run(cli.app, "run", "--quiet", "a")
        assert result.out == "out:a\n"
        assert "$ " not in result.err

    def test_the_same_bytes_piped_or_not(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("faketool", FAKE, tmp_path, monkeypatch)
        for tty in (True, False):
            assert run(cli.app, "run", "a", tty=tty).out == "out:a\n"


class TestTheOutputIsLive:
    """The tool writes to the streams it was given; nothing waits for it to exit."""

    def test_the_tool_can_ask_a_question_and_hear_the_answer(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The tool's stdin is this process's: a wrapper must not swallow an interactive prompt."""
        fake(
            "asking",
            'import sys\nanswer = sys.stdin.readline().strip()\nprint("you said " + answer)\n',
            tmp_path,
            monkeypatch,
        )
        assert run(cli.app, "run", stdin="yes\n").out == "you said yes\n"

    def test_the_first_line_reaches_a_pipe_before_the_tool_exits(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A live caller sees output while the tool is still waiting to finish."""
        body = "\n".join(["import sys", "print('first', flush=True)", "sys.stdin.readline()", "print('second', flush=True)"])
        fake("slow", body, tmp_path, monkeypatch)

        root = Path(__file__).resolve().parents[3]
        sources = [root / "examples" / "wrapper", root / "packages" / "narthex" / "src"]
        paths = [str(path) for path in sources]
        if inherited := os.environ.get("PYTHONPATH"):
            paths.append(inherited)
        process = subprocess.Popen(
            [sys.executable, "-m", "dockerish", "run"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)},
        )
        assert process.stdin is not None
        assert process.stdout is not None

        reader = ThreadPoolExecutor(max_workers=1)
        try:
            first = reader.submit(process.stdout.readline)
            assert first.result(timeout=10) == "first\n"
            process.stdin.write("continue\n")
            process.stdin.flush()
            process.stdin.close()
            second = reader.submit(process.stdout.readline)
            assert second.result(timeout=10) == "second\n"
            assert process.wait(timeout=10) == 0
        finally:
            if not process.stdin.closed:
                with suppress(BrokenPipeError, OSError):
                    process.stdin.write("continue\n")
                    process.stdin.flush()
                process.stdin.close()
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
            reader.shutdown(wait=True)
            process.stdout.close()


class TestTheDryRun:
    """A dry run names the command and runs nothing: the tool is where the side effects are."""

    def test_it_says_what_it_would_run(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        script = fake("faketool", FAKE, tmp_path, monkeypatch)
        result = run(cli.app, "--dry-run", "run", "a", "b")
        assert result.code == 0
        (record,) = result.records
        assert record["dry_run"] is True
        assert record["steps"] == [f"run {script} a b"]

    def test_nothing_runs(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        marker = tmp_path / "marker"
        fake("touching", f'from pathlib import Path\nPath("{marker}").touch()\n', tmp_path, monkeypatch)
        assert run(cli.app, "--dry-run", "run").code == 0
        assert not marker.exists()

    def test_a_real_run_does(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The other half of the same claim: outside a dry run, the body is the body."""
        marker = tmp_path / "marker"
        fake("touching", f'from pathlib import Path\nPath("{marker}").touch()\n', tmp_path, monkeypatch)
        assert run(cli.app, "run").code == 0
        assert marker.exists()


class TestFindingTheTool:
    """A tool that is not there is this app's failure, not the tool's."""

    def test_a_missing_tool_is_a_usage_error_with_a_hint(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DOCKERISH_TOOL", "no-such-tool-xyz")
        result = run(cli.app, "run", "a")
        assert result.code == 4
        assert "no-such-tool-xyz" in result.err
        assert "DOCKERISH_TOOL" in result.err

    def test_which_says_where_it_is(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        script = fake("faketool", FAKE, tmp_path, monkeypatch)
        assert run(cli.app, "which").records == [{"tool": script, "path": script}]

    def test_the_name_comes_from_the_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DOCKERISH_TOOL", "echo")
        assert cli.get_tool() == "echo"

    def test_the_path_is_the_one_the_shell_would_use(self) -> None:
        assert Path(tool.find("echo")).is_absolute()


class TestTheRestOfTheApp:
    """The other commands still behave, so the example is a whole app, not a trick."""

    def test_help_lists_the_commands(self) -> None:
        out = run(cli.app, "--help").out
        for word in ("run", "which", "version"):
            assert word in out

    def test_an_unknown_command_is_a_usage_error(self) -> None:
        assert run(cli.app, "nope").code == 2

    def test_version_lets_the_tool_say_it(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake("v", 'import sys\nprint("v1.2.3")\nsys.exit(0)\n', tmp_path, monkeypatch)
        result = run(cli.app, "version")
        assert result.out == "v1.2.3\n"
        assert result.records == []  # the tool's words are the output, not a record


class TestTheVariadicInHelp:
    """Help says the positional takes the rest of the line, and does not claim it is required."""

    def test_run_help_names_the_rest_of_the_line(self) -> None:
        out = run(cli.app, "run", "--help").out
        assert "ARGS ..." in out
        assert "[required]" not in out
