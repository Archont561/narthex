"""The entry point of the command line: ``python -m narthex_tools`` and the ``narthex`` script.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
import os
import tomllib

import pytest
from tests.cli.support import python
from tests.support import ROOT, SRC

from narthex import App
from narthex_tools import __version__
from narthex_tools.cli import app, main
from narthex_tools.cli.services.toolchain import get_toolchain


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
        assert data["project"]["scripts"]["narthex"] == "narthex_tools.cli:main"
        assert "narthex_tools.cli" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli.command_groups" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli.contracts" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli.services" in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli.commands" not in data["tool"]["setuptools"]["packages"]
        assert "narthex_tools.cli.handlers" not in data["tool"]["setuptools"]["packages"]
        assert (ROOT / "src" / "narthex_tools" / "cli" / "commands.py").is_file()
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

        app.dependency_overrides[get_toolchain] = factory
        try:
            out, err = io.StringIO(), io.StringIO()
            code, records = app.invoke(["--version"], stdout=out, stderr=err, stdin=io.StringIO(), env=dict(os.environ), cwd=ROOT)
        finally:
            app.dependency_overrides.pop(get_toolchain, None)
        assert code == 0
        assert out.getvalue() == f"narthex {__version__}\n"
        assert records == []
        assert built == []

    def test_after_a_double_dash_it_is_a_value(self) -> None:
        done = python("narthex_tools", "--", "--version", cwd=ROOT, path=str(SRC))
        assert done.returncode == 0, done.stderr
        assert "usage: narthex" in done.stdout, "the root's help is what -- without a command shows"
