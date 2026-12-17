"""Settings: the model a command takes its settings from, where each value comes from, and what type it may have.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from narthex import App, Field, Settings, converter
from narthex.settings import get_settings
from tests.core.support import Ctx, Mode, Model, Other, Required, app
from tests.support import says

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

#: A terminal wide enough that no sentence wraps; see ``run_app``.
WIDE = "1000"


class TestAnyConvertedType:
    """A setting is any type a conversion is registered for, from every layer."""

    @pytest.fixture(autouse=True)
    def _wide(self, tmp_path: Path) -> Iterator[None]:
        """The app ``wide``, whose settings are of every kind of type; its conversion is unregistered afterwards."""
        self.tmp = tmp_path

        @converter(date)
        def date_from_token(raw: str) -> date:
            return date.fromisoformat(raw)

        @dataclass
        class Wide:
            """Settings of every kind of type."""

            when: date = Field(date(2026, 1, 1), help="A day")
            price: Decimal = Field(Decimal("1.50"), help="A price")
            where: Path = Field(Path("here"), help="A path")
            ports: list[int] = Field(default_factory=list, help="Ports")
            modes: list[Mode] = Field(default_factory=list, help="Modes")

        self.wide: App[Any] = App("wide", settings=Settings(Wide))

        @self.wide.cmd
        def show(ctx: Ctx) -> Any:
            """The settings themselves."""
            return ctx.settings

        yield
        converter.unregister(date_from_token)

    def run_app(self, *argv: str, env: Mapping[str, str] | None = None) -> tuple[int, list[Any], str, str]:
        """Run the app under test; the text is laid out wide, so a sentence never wraps mid-phrase."""
        out, err = io.StringIO(), io.StringIO()
        code, records = self.wide.invoke(
            argv,
            stdout=out,
            stderr=err,
            stdin=io.StringIO(),
            env={"COLUMNS": WIDE, **(env or {})},
            cwd=self.tmp,
            interactive=False,
        )
        return code, records, out.getvalue(), err.getvalue()

    def settings(self, *argv: str, env: Mapping[str, str] | None = None) -> Any:
        code, records, _, err = self.run_app("--json", "show", *argv, env=env)
        assert (code, err) == (0, "")
        return records[0]

    def test_a_type_the_converter_knows_is_a_valid_setting(self) -> None:
        code, _, _, err = self.run_app("config", "list")
        assert (code, err) == (0, "")
        assert (
            (
                self.settings().when,
                self.settings().price,
                self.settings().where,
                self.settings().ports,
                self.settings().modes,
            )
        ) == (date(2026, 1, 1), Decimal("1.50"), Path("here"), [], [])

    def test_a_file_carries_it_when_the_value_is_of_the_kind_it_arrives_as(self) -> None:
        (self.tmp / "wide.toml").write_text(
            'when = "2026-12-05"\nprice = 2.5\nwhere = "there"\nports = [80, 443]\nmodes = ["dev", "prod"]\n',
            encoding="utf-8",
        )
        loaded = self.settings()
        assert (loaded.when, loaded.price, loaded.where) == (date(2026, 12, 5), Decimal("2.5"), Path("there"))
        assert (loaded.ports, loaded.modes) == ([80, 443], [Mode.dev, Mode.prod])

    def test_the_environment_and_set_convert_every_part(self) -> None:
        loaded = self.settings("--set", "when=2026-12-05", "--set", "price=2.50", "--set", "where=there", "--set", "ports=80, 443")
        assert (loaded.when, loaded.price, loaded.where, loaded.ports) == (date(2026, 12, 5), Decimal("2.50"), Path("there"), [80, 443])
        loaded = self.settings(env={"WIDE_WHEN": "2026-12-05", "WIDE_PORTS": "80,443", "WIDE_MODES": "dev, prod"})
        assert (loaded.when, loaded.ports, loaded.modes) == (date(2026, 12, 5), [80, 443], [Mode.dev, Mode.prod])

    def test_a_value_of_another_kind_in_a_file_is_an_error(self) -> None:
        (self.tmp / "wide.toml").write_text("when = 20261205\n", encoding="utf-8")
        code, _, _, err = self.run_app("config", "list")
        assert code == 1
        assert "setting 'when' must be date, not int" in err
        (self.tmp / "wide.toml").write_text("ports = [80, 'x']\n", encoding="utf-8")
        code, _, _, err = self.run_app("config", "list")
        assert code == 1
        assert "setting 'ports' must be list[int]: item 1 is str" in err
        (self.tmp / "wide.toml").write_text("modes = ['nope']\n", encoding="utf-8")
        code, _, _, err = self.run_app("config", "list")
        assert code == 1
        assert says(err, "setting 'modes' must be list[Mode]: item 0: 'nope' is not one of ['dev', 'prod']")
        (self.tmp / "wide.toml").write_text('when = "soon"\n', encoding="utf-8")
        code, _, _, err = self.run_app("config", "list")
        assert code == 1
        # The refusal now says what to write, rather than quoting the stdlib's own wording.
        assert "setting 'when' must be date: 'soon' is not a date; write one as YYYY-MM-DD" in err

    def test_a_file_written_from_the_settings_loads_the_same_values(self) -> None:
        code, _, _, err = self.run_app("config", "init", env={"WIDE_PORTS": "80,443"})
        assert (code, err) == (0, "")
        assert (self.tmp / "wide.toml").read_text(encoding="utf-8") == (
            'when = "2026-01-01"\nprice = 1.50\nwhere = "here"\nports = [80, 443]\nmodes = []\n'
        )
        loaded = self.settings()
        assert (loaded.when, loaded.price, loaded.where, loaded.ports) == (date(2026, 1, 1), Decimal("1.50"), Path("here"), [80, 443])

    def test_set_writes_a_value_the_file_reads_back(self) -> None:
        code, _, _, err = self.run_app("config", "set", "when=2026-12-05")
        assert (code, err) == (0, "")
        assert (self.tmp / "wide.toml").read_text(encoding="utf-8") == 'when = "2026-12-05"\n'
        assert self.settings().when == date(2026, 12, 5)

    def test_a_type_no_conversion_is_registered_for_is_still_a_startup_problem(self) -> None:
        @dataclass
        class Narrow:
            """A setting of a type the converter does not know."""

            thing: complex = Field(1j, help="A complex number")

        assert self.run_app("config", "list")[0] == 0
        narrow: App[Any] = App("narrow", settings=Settings(Narrow))
        out, err_out = io.StringIO(), io.StringIO()
        code, _ = narrow.invoke(["config", "list"], stdout=out, stderr=err_out, stdin=io.StringIO(), env={}, cwd=self.tmp, interactive=False)
        assert code == 1
        assert says(
            err_out.getvalue(),
            "settings: Narrow.thing has type complex; supported: a type a conversion is registered for",
        )


class TestSettingsModel:
    @pytest.fixture(autouse=True)
    def _sandbox(self, tmp_path: Path) -> None:
        self.tmp = tmp_path

    def run_app(self, app: App[Any], *argv: str) -> tuple[int, list[Any], str, str]:
        """Run ``app``; wide, for the same reason as above: these assert on sentences."""
        out, err = io.StringIO(), io.StringIO()
        code, records = app.invoke(
            argv,
            stdout=out,
            stderr=err,
            stdin=io.StringIO(),
            env={"COLUMNS": WIDE},
            cwd=self.tmp,
            interactive=False,
        )
        return code, records, out.getvalue(), err.getvalue()

    def test_the_settings_are_a_dependency_of_the_commands(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(app.dependency_overrides, get_settings, lambda: Settings(Other))
        code, records, _, _ = self.run_app(app, "--json", "config", "list")
        assert (code, records) == (0, [[{"key": "only", "value": "other", "source": "default"}]])

    def test_an_unknown_key_in_a_file_is_an_error(self) -> None:
        (self.tmp / "demo.toml").write_text("nope = 1\n", encoding="utf-8")
        code, _, _, err = self.run_app(app, "config", "list")
        assert code == 1
        assert "unknown setting 'nope'" in err

    def test_a_wrong_type_in_a_file_is_an_error(self) -> None:
        (self.tmp / "demo.toml").write_text('retries = "many"\n', encoding="utf-8")
        code, _, _, err = self.run_app(app, "config", "list")
        assert code == 1
        assert "setting 'retries' must be int, not str" in err

    def test_an_annotation_that_cannot_be_resolved_is_a_startup_error(self) -> None:
        def handler(ctx: Any) -> str:
            """A handler whose annotations cannot be resolved."""
            return "never"

        handler.__annotations__["ctx"] = "Undefined"
        broken: App[Any] = App("demo")
        broken.cmd(handler)
        code, _, _, err = self.run_app(broken, "handler")
        assert code == 1
        assert "handler: cannot resolve the annotations of handler" in err

    def test_a_setting_without_a_default_must_be_given(self) -> None:
        strict: App[Any] = App("demo", settings=Settings(Required))
        code, _, _, err = self.run_app(strict, "config", "list")
        assert code == 1
        assert "missing required setting 'name'" in err
        assert "DEMO_NAME" in err
        code, records, _, _ = self.run_app(strict, "--json", "--set", "name=world", "config", "get", "name")
        assert (code, records) == (0, ["world"])

    def test_the_settings_reach_every_command(self) -> None:
        with_settings: App[Ctx] = App("demo", ctx=Ctx, settings=Settings(Model))

        @with_settings.cmd
        def retries(ctx: Ctx) -> Any:
            """How often a request is retried."""
            return ctx.settings.retries

        out, err = io.StringIO(), io.StringIO()
        code, records = with_settings.invoke(["retries"], stdout=out, stderr=err, stdin=io.StringIO(), env={"DEMO_RETRIES": "7"}, cwd=self.tmp)
        assert (code, records, out.getvalue()) == (0, [7], "7\n")
