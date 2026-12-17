"""The Jinja2 environment every template is rendered with, and the templates an app may replace.

Run from the project root::

    pytest
"""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING

import pytest
from jinja2 import StrictUndefined, TemplateNotFound, UndefinedError

from narthex.shell.kinds import ShellKind
from narthex.templating.environment import environment, render
from tests.support import ROOT

if TYPE_CHECKING:
    from pathlib import Path


class TestEnvironment:
    """Text stays plain, HTML autoescapes, gaps are loud, and the last newline is kept."""

    def test_its_settings(self) -> None:
        env = environment()
        assert callable(env.autoescape)
        assert env.autoescape("output/help.txt.j2") is False
        assert env.autoescape("page.html.j2") is True
        assert env.autoescape(None) is False
        assert env.trim_blocks
        assert env.lstrip_blocks
        assert env.keep_trailing_newline
        assert env.undefined is StrictUndefined
        assert env.from_string("a\n{% if true %}\nb\n{% endif %}\n").render() == "a\nb\n"

    def test_a_name_the_context_lacks_is_an_error_not_an_empty_string(self) -> None:
        with pytest.raises(UndefinedError):
            environment().from_string("{{ missing }}").render()

    def test_its_filters(self) -> None:
        env = environment()
        assert env.from_string("{{ 'ab' | pad(4) }}|").render() == "ab  |"
        assert env.from_string("{{ 'go' | backtick }}").render() == "`go`"
        assert env.from_string("{{ 'dry-run' | metavar }}").render() == "DRY_RUN"
        assert env.from_string("{{ 'a b' | shquote }} {{ 'my-app' | shquote }}").render() == "'a b' my-app"


class TestOverrides:
    """``App(..., templates=...)``: a file of the same name in one of the directories is rendered instead."""

    @pytest.fixture(autouse=True)
    def _templates(self, tmp_path: Path) -> None:
        """A directory of templates of one's own, beside the built-in script for bash."""
        self.templates = tmp_path / "templates"
        (self.templates / "shell").mkdir(parents=True)
        self.builtin = ShellKind.bash.script("myapp")

    def test_a_file_of_the_same_name_is_rendered_instead(self) -> None:
        (self.templates / "shell" / "bash.j2").write_text("mine: {{ app }}\n")
        assert render("shell/bash.j2", overrides=[self.templates], app="myapp") == "mine: myapp\n"
        assert render("shell/zsh.j2", overrides=[self.templates], app="myapp", fn="myapp") == ShellKind.zsh.script("myapp")

    def test_the_first_directory_that_has_it_wins(self) -> None:
        other = self.templates.parent / "other"
        (other / "shell").mkdir(parents=True)
        (self.templates / "shell" / "bash.j2").write_text("first\n")
        (other / "shell" / "bash.j2").write_text("second\n")
        assert render("shell/bash.j2", overrides=[self.templates, other]) == "first\n"
        assert render("shell/bash.j2", overrides=[other, self.templates]) == "second\n"

    def test_a_template_an_override_imports_is_an_override_too(self) -> None:
        (self.templates / "shell" / "header.j2").write_text(
            "{% macro generated(app, shell, title, where) -%}\n# mine for {{ app }}\n{%- endmacro %}\n"
        )
        script = render("shell/bash.j2", overrides=[self.templates], app="myapp", fn="myapp")
        assert script == "# mine for myapp\n" + self.builtin.split("\n", 3)[3]

    def test_the_builtin_is_always_reachable_under_narthex(self) -> None:
        (self.templates / "shell" / "bash.j2").write_text("mine\n")
        script = render("narthex/shell/bash.j2", overrides=[self.templates], app="myapp", fn="myapp")
        assert script == self.builtin

    def test_a_template_that_is_nowhere_is_not_found(self) -> None:
        with pytest.raises(TemplateNotFound):
            render("shell/ksh.j2", overrides=[self.templates])


class TestPackaging:
    """Every template is data of the package that owns it, and is declared as such."""

    PACKAGE = ROOT / "src" / "narthex"

    @pytest.mark.parametrize("path", sorted(PACKAGE.rglob("*.j2")), ids=lambda path: str(path.relative_to(ROOT)))
    def test_every_template_is_declared_in_package_data(self, path: Path) -> None:
        with open(ROOT / "pyproject.toml", "rb") as stream:
            declared = tomllib.load(stream)["tool"]["setuptools"]["package-data"]
        package = path.relative_to(self.PACKAGE).parts[0]
        globs = declared.get(f"narthex.{package}", [])
        assert any(path.relative_to(self.PACKAGE / package).match(glob) for glob in globs)
