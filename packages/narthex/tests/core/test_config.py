"""The built-in ``<app> config`` commands: ``path``, ``list``, ``get``, ``set`` and ``init``.

Run from the project root::

    pytest

The commands are an ordinary command group: each takes the settings as a
``Depends`` and its inputs as ``Field`` defaults.
"""

from __future__ import annotations

import io
import json
import shlex
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, Settings
from tests.core.support import Model, app
from tests.support import Result, Run

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

#: A terminal wide enough that no sentence wraps; see ``run_app``.
WIDE = "1000"

scenarios("core/config.feature")


class ConfigCase:
    @pytest.fixture(autouse=True)
    def _sandbox(self, tmp_path: Path) -> Iterator[None]:
        """A directory of its own, and no dependency of ``demo`` is overridden afterwards."""
        self.tmp = tmp_path
        yield
        app.dependency_overrides.clear()

    def run_app(self, *argv: str, env: Mapping[str, str] | None = None, tty: bool = True) -> tuple[int, list[Any], str, str]:
        """Run ``demo <argv>``: ``(exit code, records, stdout, stderr)``; a person reads it unless ``tty=False``.

        The text is laid out for a wide terminal, because these tests assert on
        sentences -- "already exists" -- and an error tree wraps a sentence to the
        width it is given. Left at 80, the answer depends on how long pytest's
        temporary directory happens to be, which is not what any of this is about.
        A test that means to prove the layout for a narrow terminal passes
        ``env={"COLUMNS": ...}`` and says so.
        """
        out, err = io.StringIO(), io.StringIO()
        code, records = app.invoke(
            argv,
            stdout=out,
            stderr=err,
            stdin=io.StringIO(),
            env={"COLUMNS": WIDE, **(env or {})},
            cwd=self.tmp,
            interactive=False,
            tty=tty,
        )
        return code, records, out.getvalue(), err.getvalue()

    def rows(self, *argv: str, env: Mapping[str, str] | None = None) -> dict[str, Any]:
        """``key -> (value, source)`` as ``config list --json`` reports it."""
        code, _, out, _ = self.run_app("--json", "config", "list", *argv, env=env)
        assert code == 0
        return {row["key"]: (row["value"], row["source"]) for row in json.loads(out)}


class TestPathCommand(ConfigCase):
    def test_it_names_the_files_in_use(self) -> None:
        code, records, _, err = self.run_app("--json", "config", "path")
        assert (code, err) == (0, "")
        assert records == [{"format": "toml", "global": None, "local": None}]

    def test_it_finds_the_local_file(self) -> None:
        local = self.tmp / ".demo.toml"
        local.write_text("retries = 5\n", encoding="utf-8")
        _, records, _, _ = self.run_app("--json", "config", "path")
        assert records[0]["local"] == str(local)
        assert self.rows()["retries"] == (5, "local")

    def test_two_files_in_one_directory_are_an_error(self) -> None:
        (self.tmp / "demo.toml").write_text("", encoding="utf-8")
        (self.tmp / ".demo.toml").write_text("", encoding="utf-8")
        code, _, _, err = self.run_app("config", "list")
        assert code == 1
        assert "two config files in" in err

    def test_a_global_file_is_named_and_read(self) -> None:
        global_path = self.tmp / "global.toml"
        global_path.write_text('url = "https://global.test"\n', encoding="utf-8")
        with_global: App[Any] = App("demo", settings=Settings(Model, global_path=global_path))
        out, err = io.StringIO(), io.StringIO()
        code, records = with_global.invoke(["--json", "config", "path"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=self.tmp)
        assert (code, records[0]["global"]) == (0, str(global_path))
        out, err = io.StringIO(), io.StringIO()
        code, records = with_global.invoke(["--json", "config", "list"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=self.tmp)
        assert (code, records[0][0]) == (0, {"key": "url", "value": "https://global.test", "source": "global"})


class TestListCommand(ConfigCase):
    def test_every_setting_with_its_value_and_source(self) -> None:
        code, _, out, err = self.run_app("--json", "config", "list")
        assert (code, err) == (0, "")
        assert json.loads(out) == (
            [
                {"key": "url", "value": "https://example.test", "source": "default"},
                {"key": "token", "value": "********", "source": "default"},
                {"key": "retries", "value": 3, "source": "default"},
                {"key": "tags", "value": [], "source": "default"},
                {"key": "mode", "value": "dev", "source": "default"},
            ]
        )

    def test_a_secret_is_masked_unless_revealed(self) -> None:
        env = {"DEMO_TOKEN": "s3cret"}
        assert self.rows(env=env)["token"] == ("********", "env")
        assert self.rows("--reveal", env=env)["token"] == ("s3cret", "env")

    def test_the_layers_override_each_other(self) -> None:
        (self.tmp / "demo.toml").write_text("retries = 5\n", encoding="utf-8")
        assert self.rows()["retries"] == (5, "local")
        assert self.rows(env={"DEMO_RETRIES": "7"})["retries"] == (7, "env")
        code, _, out, _ = self.run_app("--json", "--set", "retries=9", "config", "list")
        assert (code, json.loads(out)[2]["source"]) == (0, "override")

    def test_the_environment_reads_a_list_and_an_enum(self) -> None:
        rows = self.rows(env={"DEMO_TAGS": "a, b", "DEMO_MODE": "prod"})
        assert rows["tags"] == (["a", "b"], "env")
        assert rows["mode"] == ("prod", "env")


class TestGetCommand(ConfigCase):
    def test_it_prints_one_setting(self) -> None:
        assert self.run_app("config", "get", "retries")[2] == "3\n"
        assert self.run_app("config", "get", "url")[2] == "https://example.test\n"

    def test_a_secret_is_masked_unless_revealed(self) -> None:
        env = {"DEMO_TOKEN": "s3cret"}
        assert self.run_app("config", "get", "token", env=env)[2] == "********\n"
        assert self.run_app("config", "get", "token", "--reveal", env=env)[2] == "s3cret\n"

    def test_an_unknown_setting_is_a_usage_error(self) -> None:
        code, _, out, err = self.run_app("config", "get", "nope")
        assert (code, out) == (2, "")
        assert "unknown setting 'nope'" in err
        assert "known settings: url, token, retries, tags, mode" in err

    def test_the_key_is_required(self) -> None:
        code, _, _, err = self.run_app("config", "get")
        assert code == 2
        assert "missing <key>" in err


class TestSetCommand(ConfigCase):
    def test_it_writes_the_local_file(self) -> None:
        code, records, _, _ = self.run_app("--json", "config", "set", "retries=7")
        target = self.tmp / "demo.toml"
        assert (code, records) == (0, [{"key": "retries", "value": 7, "file": str(target)}])
        assert target.read_text(encoding="utf-8") == "retries = 7\n"
        assert self.rows()["retries"] == (7, "local")

    def test_it_keeps_the_other_settings_of_the_file(self) -> None:
        target = self.tmp / "demo.toml"
        target.write_text('url = "https://kept.test"\nretries = 1\n', encoding="utf-8")
        self.run_app("config", "set", "retries=2")
        assert target.read_text(encoding="utf-8") == 'url = "https://kept.test"\nretries = 2\n'

    def test_a_secret_is_written_but_masked_in_the_record(self) -> None:
        _, records, _, _ = self.run_app("--json", "config", "set", "token=abc")
        assert records[0]["value"] == "********"
        assert (self.tmp / "demo.toml").read_text(encoding="utf-8") == 'token = "abc"\n'

    def test_a_list_is_comma_separated(self) -> None:
        _, records, _, _ = self.run_app("--json", "config", "set", "tags=a,b")
        assert records[0]["value"] == ["a", "b"]
        assert (self.tmp / "demo.toml").read_text(encoding="utf-8") == 'tags = ["a", "b"]\n'

    def test_a_dry_run_writes_nothing(self) -> None:
        target = self.tmp / "demo.toml"
        code, records, out, _ = self.run_app("--dry-run", "config", "set", "retries=7", env={"COLUMNS": "200"})
        assert (code, out) == (0, f"would set retries in {target}\nkey:   retries\nvalue: 7\nfile:  {target}\n")
        assert records == [{"dry_run": True, "steps": [f"set retries in {target}"]}, {"key": "retries", "value": 7, "file": str(target)}]
        assert not target.exists()

    def test_an_invalid_value_changes_nothing(self) -> None:
        code, _, _, err = self.run_app("config", "set", "retries=many")
        assert code == 2
        assert "invalid value for retries" in err
        assert not (self.tmp / "demo.toml").exists()

    def test_it_needs_key_equals_value(self) -> None:
        code, _, _, err = self.run_app("config", "set", "retries")
        assert code == 2
        assert "expected KEY=VALUE, not 'retries'" in err

    def test_an_unknown_setting_is_a_usage_error(self) -> None:
        code, _, _, err = self.run_app("config", "set", "nope=1")
        assert code == 2
        assert "unknown setting 'nope'" in err

    def test_a_global_file_is_needed_for_the_global_scope(self) -> None:
        code, _, _, err = self.run_app("config", "set", "retries=7", "--scope", "global")
        assert code == 2
        assert "this app has no global config file" in err
        assert "pass --scope local" in err

    def test_the_global_scope_writes_the_global_file(self) -> None:
        global_path = self.tmp / "global.toml"
        with_global: App[Any] = App("demo", settings=Settings(Model, global_path=global_path))
        out, err = io.StringIO(), io.StringIO()
        code, records = with_global.invoke(
            ["--json", "config", "set", "retries=7", "--scope", "global"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=self.tmp
        )
        assert (code, records[0]["file"]) == (0, str(global_path))
        assert global_path.read_text(encoding="utf-8") == "retries = 7\n"


class TestInitCommand(ConfigCase):
    def test_it_writes_the_current_values_and_leaves_secrets_empty(self) -> None:
        code, records, _, _ = self.run_app("--json", "config", "init", env={"DEMO_TOKEN": "s3cret", "DEMO_RETRIES": "7"})
        target = self.tmp / "demo.toml"
        assert (code, records) == (0, [{"file": str(target), "settings": 5}])
        assert target.read_text(encoding="utf-8") == 'url = "https://example.test"\ntoken = ""\nretries = 7\ntags = []\nmode = "dev"\n'

    def test_it_refuses_to_overwrite(self) -> None:
        self.run_app("config", "init")
        code, _, _, err = self.run_app("config", "init")
        assert code == 5
        assert "already exists" in err
        assert "pass --force to overwrite it" in err

    def test_force_overwrites(self) -> None:
        self.run_app("config", "init")
        code, _, _, _ = self.run_app("config", "init", "--force", env={"DEMO_RETRIES": "9"})
        assert code == 0
        assert self.rows()["retries"] == (9, "local")

    def test_a_dry_run_writes_nothing(self) -> None:
        target = self.tmp / "demo.toml"
        code, records, out, _ = self.run_app("--dry-run", "config", "init", env={"COLUMNS": "200"})
        assert (code, out) == (0, f"would write {target}\nfile:     {target}\nsettings: 5\n")
        assert records == [{"dry_run": True, "steps": [f"write {target}"]}, {"file": str(target), "settings": 5}]
        assert not target.exists()


@given(parsers.parse('the file "{name}" holds {text}'))
def the_file_holds(tmp_path: Path, name: str, text: str) -> None:
    (tmp_path / name).write_text(text + "\n", encoding="utf-8")


@when(parsers.parse('I run "{command}"'), target_fixture="result")
def i_run(run: Run, tmp_path: Path, command: str) -> Result:
    # Wide, because the assertions are on sentences ("already exists") and an
    # error tree wraps one to the width it is given -- which would make the
    # answer depend on the length of pytest's temporary directory.
    return Result(*run(app, *shlex.split(command), cwd=tmp_path, width=int(WIDE)))


@when(parsers.parse('I run "{command}" with {name}={value}'), target_fixture="result")
def i_run_with(run: Run, tmp_path: Path, command: str, name: str, value: str) -> Result:
    # ``width`` and ``env`` both: the harness puts the width into the environment it
    # hands the run, so a variable named here cannot mask it.
    return Result(*run(app, *shlex.split(command), cwd=tmp_path, env={name: value}, width=int(WIDE)))


@then(parsers.parse('"{key}" is {value} from "{source}"'))
def the_setting_is(result: Result, key: str, value: str, source: str) -> None:
    rows = {row["key"]: (row["value"], row["source"]) for row in json.loads(result.out)}
    assert rows[key] == (json.loads(value), source)


@then(parsers.parse('the file "{name}" holds {text}'))
def the_file_holds_exactly(tmp_path: Path, name: str, text: str) -> None:
    assert (tmp_path / name).read_text(encoding="utf-8") == text + "\n"


@then(parsers.parse('the file "{name}" contains {text}'))
def the_file_contains(tmp_path: Path, name: str, text: str) -> None:
    assert text in (tmp_path / name).read_text(encoding="utf-8")


@then(parsers.parse('there is no file "{name}"'))
def there_is_no_file(tmp_path: Path, name: str) -> None:
    assert not (tmp_path / name).exists()
