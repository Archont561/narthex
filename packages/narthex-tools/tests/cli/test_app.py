"""The entry point of the command line: ``python -m narthex_tools`` and the ``narthex`` script.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
import json
import os
import textwrap
import tomllib
from pathlib import Path

import pytest
from tests.cli.support import python, script
from tests.support import ROOT, SRC

from narthex import App
from narthex_tools import __version__
from narthex_tools.app import app, main
from narthex_tools.providers import get_toolchain_service

#: How many times the entry point is started in a row (task-93). The abort this
#: guards against was one interpreter in hundreds, so ten is the smallest loop
#: the 3.11 job can hold cheaply -- not a stress test.
ENTRY_INVOCATIONS = 10


class TestEntryPoint:
    def test_python_dash_m_runs_the_cli(self) -> None:
        done = python("narthex_tools", "version", cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        assert done.stdout.strip()
        done = python("narthex_tools", "--help", cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        assert "usage: narthex" in done.stdout
        assert "check" in done.stdout
        assert "new" in done.stdout

    def test_every_interpreter_that_starts_the_cli_leaves_it_cleanly(self) -> None:
        """Ten runs in a row, each a fresh interpreter (task-93).

        The command answered and the interpreter then aborted while finalizing,
        with ``PyGILState_Release: thread state ... must be current when
        releasing`` on stderr -- so what is asserted here is the exit status of
        every run, and the stderr of the one that was not clean.
        """
        for attempt in range(1, ENTRY_INVOCATIONS + 1):
            done = python("narthex_tools", "version", cwd=ROOT, path=str(SRC))
            assert done.returncode == 0, f"invocation {attempt} of {ENTRY_INVOCATIONS} exited {done.returncode}:\n{done.stderr}"
            assert done.stdout.strip(), f"invocation {attempt} of {ENTRY_INVOCATIONS} printed nothing"

    @pytest.mark.skipif(not Path("/proc/self/task").is_dir(), reason="the thread list is Linux's own")
    def test_the_native_runtime_is_joined_before_the_interpreter_ends(self) -> None:
        """The binding's workers are gone once its exit hook has run (task-93).

        The abort was a runtime worker still inside Python while the interpreter
        finalized, so what matters is that the runtime that ran an invocation is
        the binding's own and that its threads are joined before finalization.
        ``narthex_native.shutdown`` *is* the hook that exit runs, so the test runs
        what exit runs -- in a child process of its own, because a shut-down
        runtime cannot serve another invocation.

        The child samples the task table for a bounded moment instead of reading
        it once: the hook joins every worker, and Linux drops a joined thread's
        ``/proc`` entry a moment after the join returns (two of twenty-five runs
        on 3.11 still listed one worker for under twenty milliseconds). A hook
        that left workers running shows up as a table that never clears.
        """
        source = textwrap.dedent(
            """
            import contextlib, io, json, os, time

            import narthex_native
            from narthex_tools.app import main


            def workers():
                names = []
                for task in os.listdir("/proc/self/task"):
                    try:
                        with open(f"/proc/self/task/{task}/comm", encoding="utf-8") as comm:
                            names.append(comm.read().strip())
                    except OSError:
                        continue
                return sorted(name for name in names if name.startswith("narthex-native"))


            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    main(["version"])
                except SystemExit:
                    pass
            before = workers()
            narthex_native.shutdown()
            deadline = time.monotonic() + 2.0
            samples = []
            while True:
                samples.append(len(workers()))
                if samples[-1] == 0 or time.monotonic() > deadline:
                    break
                time.sleep(0.02)
            print("NARTHEX-WORKERS", json.dumps({"before": before, "samples": samples}))
            """
        )
        done = script(source, cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        reported = [line for line in done.stdout.splitlines() if line.startswith("NARTHEX-WORKERS ")]
        assert reported, done.stdout
        answer = json.loads(reported[-1].removeprefix("NARTHEX-WORKERS "))
        assert answer["before"], "the invocation did not run on the binding's own runtime"
        assert answer["samples"][-1] == 0, f"the exit hook left a worker behind: {answer['samples']}"

    def test_the_console_main_executes_the_native_binding(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import narthex_native

        original = narthex_native.run
        calls: list[list[str]] = []

        def tracked(document: str, argv: list[str], **kwargs: object) -> object:
            calls.append(argv)
            return original(document, argv, **kwargs)

        monkeypatch.setattr(narthex_native, "run", tracked)
        with pytest.raises(SystemExit) as caught:
            main(["--version"])
        assert caught.value.code == 0
        assert calls == [["--version"]]

    def test_the_script_alias_points_at_the_cli(self) -> None:
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        assert data["project"]["scripts"]["narthex"] == "narthex_tools.app:main"
        assert "narthex_tools.app" not in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.commands" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.contracts" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.services" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.adapters" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli" not in data["tool"]["setuptools"]["packages"]
        assert (ROOT / "src" / "narthex_tools" / "commands" / "__init__.py").is_file()
        assert (ROOT / "src" / "narthex_tools" / "__main__.py").is_file()
        assert callable(main)
        assert isinstance(app, App)
        assert app.name == "narthex"


class TestVersion:
    def test_the_root_version_flag_prints_the_name_and_the_version(self) -> None:
        done = python("narthex_tools", "--version", cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        assert done.stdout == f"narthex {__version__}\n"

    def test_the_version_flag_wins_wherever_it_stands(self) -> None:
        for line in (["--version"], ["--version", "check"], ["check", "--version"]):
            done = python("narthex_tools", *line, cwd=ROOT, path=str(SRC))
            assert done.returncode == 0, (line, done.stderr)
            assert done.stdout == f"narthex {__version__}\n", line

    def test_the_version_flag_constructs_nothing(self) -> None:
        """AC3: no provider is built for ``--version`` -- the toolchain, which touches the disk, is never asked."""
        built: list[str] = []

        def factory() -> object:
            built.append("toolchain")
            raise AssertionError("--version must not construct a provider")

        app.dependency_overrides[get_toolchain_service] = factory
        try:
            out, err = io.StringIO(), io.StringIO()
            code, records = app.invoke(["--version"], stdout=out, stderr=err, stdin=io.StringIO(), env=dict(os.environ), cwd=ROOT)
        finally:
            app.dependency_overrides.pop(get_toolchain_service, None)
        assert code == 0
        assert out.getvalue() == f"narthex {__version__}\n"
        assert records == []
        assert built == []

    def test_after_a_double_dash_it_is_a_value(self) -> None:
        done = python("narthex_tools", "--", "--version", cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        assert "usage: narthex" in done.stdout, "the root's help is what -- without a command shows"
