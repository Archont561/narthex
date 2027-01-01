"""What the package promises to install and to run: no required dependencies, and extras that say what they are for.

The promise in ``pyproject.toml`` is that ``dependencies`` is empty and a plain
app runs without Jinja2, Rich or the MCP SDK. A promise about what is *absent*
cannot be checked by reading the manifest alone -- an eager ``import rich`` three
layers down would break it silently -- so these tests take the modules away and
run a real app.

Run from the project root::

    pytest
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

#: A program that takes the three optional packages away and then uses the framework anyway.
WITHOUT_EXTRAS = """
import sys

class Away:
    \"\"\"Make a package unimportable, as if it had never been installed.\"\"\"
    def __init__(self, *names):
        self.names = names
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in self.names:
            raise ImportError(f'{name} is not installed')
        return None

sys.meta_path.insert(0, Away('rich', 'jinja2', 'mcp'))

from narthex import App, Option
from narthex.testing import run

app = App('demo')

@app.cmd
def greet(name: str = Option('world', help='Who to greet')) -> str:
    \"\"\"Say hello.\"\"\"
    return f'Hello, {name}!'

plain = run(app, 'greet')
json_line = run(app, '--json', 'greet')
assert (plain.code, plain.records) == (0, ['Hello, world!']), (plain.code, plain.err)
assert (json_line.code, json_line.records) == (0, ['Hello, world!']), (json_line.code, json_line.err)
print('ran without rich, jinja2 and mcp')
"""

#: The same, with a record and a table and an error, so that every layout is exercised without Rich.
LAYOUTS_WITHOUT_RICH = """
import sys

class Away:
    def __init__(self, *names):
        self.names = names
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in self.names:
            raise ImportError(f'{name} is not installed')
        return None

sys.meta_path.insert(0, Away('rich', 'jinja2'))

from narthex import App, NarthexError
from narthex.testing import run

app = App('demo')

assert type(app.output).__name__ == 'PlainOutput', type(app.output).__name__

@app.cmd
def rows() -> list:
    \"\"\"A table.\"\"\"
    return [{'id': 1, 'name': 'a'}, {'id': 2, 'name': 'b'}]

@app.cmd
def record() -> dict:
    \"\"\"One record.\"\"\"
    return {'amount': 10, 'total': 12}

@app.cmd
def boom() -> str:
    \"\"\"Fail with a hint.\"\"\"
    raise NarthexError('not today', hint='try tomorrow')

table = run(app, 'rows')
one = run(app, 'record')
failed = run(app, 'boom')

assert table.code == 0 and 'id' in table.out and 'a' in table.out, table.err
assert one.code == 0 and 'amount' in one.out and '12' in one.out, one.err
assert failed.code == 1 and 'not today' in failed.err and 'try tomorrow' in failed.err, failed.err
assert run(app, '--json', '--help').code == 0, 'the JSON help needs no template'
print('laid out a table, a record, a failure and the JSON help without rich or jinja2')
print('the JSON help needs no template: it is built from the node')
"""

#: Text help is rendered from a Jinja2 template, so it needs the templates extra -- and says so.
HELP_WITHOUT_TEMPLATES = """
import sys

class Away:
    def __init__(self, *names):
        self.names = names
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in self.names:
            raise ImportError(f'{name} is not installed')
        return None

sys.meta_path.insert(0, Away('jinja2'))

from narthex import App
from narthex.testing import run

app = App('demo')

@app.cmd
def greet() -> str:
    \"\"\"Say hello.\"\"\"
    return 'hello'

result = run(app, '--help')
print('CODE', result.code)
print(result.err)
"""


def run_program(source: str) -> subprocess.CompletedProcess[str]:
    """Run a program in a fresh interpreter, with this project on its path."""
    command = [sys.executable, "-c", source]
    options = {
        "capture_output": True,
        "text": True,
        "cwd": ROOT,
        "env": {"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"},
        "timeout": 120,
        "shell": False,
    }
    return subprocess.run(command, **options)  # noqa: S603


class TestTheManifest:
    """What the runtime distribution declares."""

    def project(self) -> dict[str, Any]:
        with (ROOT / "pyproject.toml").open("rb") as handle:
            loaded: dict[str, Any] = tomllib.load(handle)
        project: dict[str, Any] = loaded["project"]
        return project

    def test_runtime_release_version_is_the_current_release(self) -> None:
        assert self.project()["version"] == "0.2.0"

    def test_nothing_is_required_but_the_typing_backport_on_old_pythons(self) -> None:
        """Everything an app may never use is an extra. The one dependency is pure Python and 3.11/3.12 only."""
        required = self.project()["dependencies"]
        assert required == ["typing-extensions>=4.4; python_version < '3.13'"], required
        assert "3.13" in required[0], "it must disappear on 3.13, where TypeVar takes a default itself"

    def test_the_three_optional_packages_are_offered_as_extras(self) -> None:
        extras = self.project()["optional-dependencies"]
        assert set(extras) >= {"templates", "rich", "agents", "all"}
        assert any(entry.startswith("jinja2") for entry in extras["templates"])
        assert any(entry.startswith("rich") for entry in extras["rich"])
        assert any(entry.startswith("mcp") for entry in extras["agents"])

    def test_the_all_extra_carries_every_optional_package(self) -> None:
        """``all`` is the union of runtime features; developer commands live in ``narthex-tools``."""
        extras = self.project()["optional-dependencies"]
        # ``dev`` is the gate's environment, not something an app installs.
        bought = {entry for name, group in extras.items() if name not in {"all", "dev"} for entry in group}
        assert sorted(extras["all"]) == sorted(bought)

    def test_the_metadata_a_reader_needs_is_declared(self) -> None:
        """A wheel with no README, no licence and no author is a package nobody can judge."""
        project = self.project()
        assert project["readme"] == "README.md"
        assert project["license"] == "MIT"
        assert project["license-files"] == ["LICENSE"]
        assert project["authors"], "an author or an organisation, not an empty list"
        assert project["urls"], "where to read more, and where to report a bug"
        assert any("3.11" in classifier for classifier in project["classifiers"])
        assert any("3.13" in classifier for classifier in project["classifiers"])

    def test_the_readme_is_a_file_that_exists(self) -> None:
        assert (ROOT / "README.md").is_file()
        assert (ROOT / "LICENSE").is_file()

    def test_the_runtime_distribution_does_not_ship_a_console_script(self) -> None:
        assert "scripts" not in tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    def test_the_runtime_has_no_toolchain_extra(self) -> None:
        """The CLI is a companion distribution, not an extra on the runtime package."""
        assert "toolchain" not in self.project()["optional-dependencies"]

    def test_typing_extensions_is_never_an_extra_an_app_can_skip(self) -> None:
        """It is unconditional on 3.11/3.12, so offering it as an extra would only make the import fail later."""
        extras = self.project()["optional-dependencies"]
        assert not any("typing-extensions" in entry for group in extras.values() for entry in group)


class TestRunningWithoutTheExtras:
    """A plain runtime app runs, with none of the optional packages installed."""

    def test_a_plain_app_runs_and_prints_json(self) -> None:
        done = run_program(WITHOUT_EXTRAS)
        assert done.returncode == 0, done.stderr
        assert "ran without rich, jinja2 and mcp" in done.stdout

    def test_every_layout_works_without_rich(self) -> None:
        """A table, a record and a failure are laid out by ``PlainOutput``; only the decoration is missing."""
        done = run_program(LAYOUTS_WITHOUT_RICH)
        assert done.returncode == 0, done.stderr
        assert "without rich or jinja2" in done.stdout

    def test_the_json_help_needs_no_template_either(self) -> None:
        """``--json --help`` is built from the node, so it is the one form that needs nothing at all."""
        done = run_program(LAYOUTS_WITHOUT_RICH)
        assert "the JSON help" in done.stdout  # the probe asserts ``run(app, "--json", "--help").code == 0``

    def test_the_text_help_is_the_one_thing_that_needs_templates(self) -> None:
        """It is rendered from a Jinja2 template: the failure names the extra rather than saying 'No module'."""
        done = run_program(HELP_WITHOUT_TEMPLATES)
        assert "pip install narthex[templates]" in done.stdout + done.stderr


class TestTheSourceDistribution:
    """The sdist carries the runtime source and required project metadata only."""

    def test_the_tarball_contains_source_but_not_repository_contents(self) -> None:
        import tarfile
        import tempfile

        build_script = ROOT.parents[1] / "tools" / "src" / "narthex_repo" / "build_distribution.py"
        with tempfile.TemporaryDirectory() as scratch:
            command = [sys.executable, str(build_script), "narthex", "--sdist-only", "--outdir", scratch]
            options = {"capture_output": True, "text": True, "check": False, "timeout": 300, "shell": False}
            built = subprocess.run(command, **options)  # noqa: S603
            if built.returncode != 0:
                pytest.skip(f"the build backend is not installed here: {built.stderr.strip().splitlines()[-1:]}")
            archive = next(Path(scratch).glob("*.tar.gz"))
            with tarfile.open(archive) as tar:
                names = ["/".join(name.split("/")[1:]) for name in tar.getnames()]

        roots = {name.split("/")[0] for name in names if name}
        # Setuptools synthesizes setup.cfg in sdists, even when the source has none.
        allowed_roots = {
            "LICENSE",
            "PKG-INFO",
            "README.md",
            "narthex.egg-info",
            "pyproject.toml",
            "setup.cfg",
            "src",
            "Cargo.toml",
            "Cargo.lock",
            "crates",
        }
        assert {"LICENSE", "README.md", "pyproject.toml", "src", "Cargo.toml", "Cargo.lock", "crates"} <= roots, sorted(roots)
        assert roots <= allowed_roots, sorted(roots - allowed_roots)
        assert "src/narthex/__init__.py" in names
        assert "src/narthex/runtime/native.py" in names
        assert "src/narthex/runtime/invocation.py" in names
        assert not [name for name in names if "src/narthex/runtime/argv/" in name], "the deleted parser is gone from the sdist"
        assert "src/narthex/output/templates/help.txt.j2" in names
        assert "crates/narthex-py/Cargo.toml" in names
        assert "crates/narthex-py/src/lib.rs" in names
        assert not [name for name in names if "__pycache__" in name], "the tarball carries bytecode"
        assert names.count("PKG-INFO") == 1, "the sdist carries its standard top-level metadata"
        assert not any(name.startswith("src/narthex.egg-info/") for name in names), "egg-info must not leak into the import root"
