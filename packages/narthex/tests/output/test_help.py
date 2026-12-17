"""The help of an app: the built-in Jinja2 template, and the templates an app names in its place.

Run from the project root::

    pytest
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from narthex import App, AppContext, Field
from narthex.output.help import help_context, render_help
from tests.support import Run, says

if TYPE_CHECKING:
    from pathlib import Path

WIDE = {"COLUMNS": "200"}
"""A terminal wide enough for every line of the help to stay on one line."""

APP_USAGE = "usage: myapp <command> [options]\n"
"""The first line of the help of the sample app."""

GLOBAL_OPTIONS = """
global options:
  -h, --help            Show this help and exit.
  --json                Write records as NDJSON, one JSON document per line.
  --table               Lay records out as a table even when stdout is not a terminal.
  --dry-run             Run a command's plan steps without their bodies.
  --no-input            Never prompt; a missing input is an error.
  -y, --yes             Answer every confirmation with yes.
  --set KEY=VALUE       Override one setting; may be repeated.
  --debug               Print a traceback when a command fails.
  --no-color            Write no ANSI styles.
  --version             Print the version of the app and exit.
"""
"""The last section of every help: the flags of the root."""

APP_HELP = (
    APP_USAGE
    + """
An app.

More about it.

commands:
  close                 Close the month.

sub-apps:
  invoice               Invoices.
  shell                 An interactive session, and the completion scripts for bash, zsh, fish and PowerShell.
"""
    + GLOBAL_OPTIONS
)
"""The help of the sample app with the built-in template."""


def sample(root: dict[str, Any] | None = None, sub: dict[str, Any] | None = None) -> App[Any]:
    """An app with a command that has one of everything, and a sub-app of its own.

    ``root`` and ``sub`` are what the two apps are declared with, such as
    ``templates`` and ``help_template``.
    """
    app: App[Any] = App("myapp", help="An app.\n\nMore about it.", **(root or {}))
    child: App[Any] = App("invoice", help="Invoices.", **(sub or {}))
    app.include(child)

    @app.cmd
    def close(
        ctx: AppContext[Any],
        month: str,
        *,
        state: Literal["open", "paid"] = Field("open", help="What state"),
        tags: list[str] = Field(default_factory=list, help="Tags"),
        token: str = Field("", secret=True, help="A token"),
        force: bool = Field(False, help="Force it"),
    ) -> str:
        """Close the month.

        A longer description.
        """
        return "ok"

    @child.cmd
    def show() -> list[str]:
        """Show an invoice."""
        return []

    return app


class TestBuiltin:
    """What the built-in template writes, pinned: a change in the layout of the help is a decision."""

    def test_the_help_of_the_app(self, run: Run) -> None:
        code, records, out, err = run(sample(), "--help", env=WIDE)
        assert (code, records, err) == (0, [], "")
        assert out == APP_HELP

    def test_the_help_of_a_command(self, run: Run) -> None:
        code, _, out, err = run(sample(), "close", "--help", env=WIDE)
        assert (code, err) == (0, "")
        assert out == (
            "usage: myapp close [options] MONTH\n"
            "\n"
            "Close the month.\n"
            "\n"
            "A longer description.\n"
            "\n"
            "arguments:\n"
            "  MONTH                 [required]\n"
            "\n"
            "options:\n"
            "  --state STATE         What state (open|paid) (default: open)\n"
            "  --tags TAGS ...       Tags\n"
            "  --token TOKEN         A token (secret) (default: )\n"
            "  --force, --no-force   Force it (default: False)\n" + GLOBAL_OPTIONS
        )

    def test_the_help_of_a_sub_app(self, run: Run) -> None:
        code, _, out, err = run(sample(), "invoice", "--help", env=WIDE)
        assert (code, err) == (0, "")
        assert out == (
            "usage: myapp invoice <command> [options]\n\nInvoices.\n\ncommands:\n  show                  Show an invoice.\n" + GLOBAL_OPTIONS
        )

    def test_the_help_is_wrapped_to_the_terminal(self, run: Run) -> None:
        code, _, out, _ = run(sample(), "--help", env={"COLUMNS": "40"})
        assert code == 0
        assert "  shell                 An interactive\nsession, and the completion scripts for\n" in out
        assert "bash, zsh, fish and PowerShell.\n" in out

    def test_render_help_renders_a_node_with_the_built_in_template(self) -> None:
        assert render_help(sample().tree()) == APP_HELP

    def test_what_a_template_is_given(self) -> None:
        context = help_context(sample().tree().commands["close"])
        assert (context["path"], context["usage"], context["summary"], context["description"]) == (
            "myapp close",
            "myapp close [options] MONTH",
            "Close the month.",
            "A longer description.",
        )
        assert (context["app_help"], context["commands"], context["apps"]) == ("", [], [])
        assert context["arguments"] == [
            {
                "name": "month",
                "flag": "",
                "metavar": "MONTH",
                "positional": True,
                "repeatable": False,
                "negatable": False,
                "help": "",
                "choices": [],
                "secret": False,
                "variadic": False,
                "required": True,
                "default": None,
            }
        ]
        assert context["options"][0] == {
            "name": "state",
            "flag": "--state",
            "metavar": "STATE",
            "positional": False,
            "repeatable": False,
            "negatable": False,
            "help": "What state",
            "choices": ["open", "paid"],
            "secret": False,
            "variadic": False,
            "required": False,
            "default": "open",
        }
        # A list has no default of its own to show, and a flag has none either.
        assert [(option["repeatable"], option["default"]) for option in context["options"]] == [
            (False, "open"),
            (True, None),
            (False, ""),
            (False, "False"),
        ]
        assert context["globals"][0] == {"flags": "-h, --help", "help": "Show this help and exit."}


class TestUserTemplate:
    """An app lays its help out itself: with a file of the built-in's name, or with a template it names."""

    def test_a_file_of_the_same_name_in_a_templates_directory_is_rendered_instead(self, run: Run, tmp_path: Path) -> None:
        template = tmp_path / "output" / "help.txt.j2"
        template.parent.mkdir()
        template.write_text("{{ usage }} -- {{ commands | length }} command(s)\n", encoding="utf-8")
        code, _, out, err = run(sample({"templates": tmp_path}), "--help", env=WIDE)
        assert (code, out, err) == (0, "myapp <command> [options] -- 1 command(s)\n", "")

    def test_an_app_names_another_template(self, run: Run, tmp_path: Path) -> None:
        (tmp_path / "brief.j2").write_text("{{ path }} ({{ commands | length }} command(s))\n", encoding="utf-8")
        app = sample({"templates": tmp_path, "help_template": "brief.j2"})
        assert run(app, "--help", env=WIDE)[2] == "myapp (1 command(s))\n"
        assert run(app, "close", "--help", env=WIDE)[2] == "myapp close (0 command(s))\n"

    def test_a_template_extends_the_built_in_one(self, run: Run, tmp_path: Path) -> None:
        template = tmp_path / "output" / "help.txt.j2"
        template.parent.mkdir()
        template.write_text(
            '{% extends "narthex/output/help.txt.j2" %}\n{% block usage %}{{ super() }}\n  (c) ACME\n{% endblock %}\n',
            encoding="utf-8",
        )
        code, _, out, err = run(sample({"templates": tmp_path}), "--help", env=WIDE)
        assert (code, err) == (0, "")
        assert out == APP_HELP.replace(APP_USAGE, APP_USAGE + "\n  (c) ACME\n", 1)

    def test_the_template_of_the_root_is_used_for_everything_under_it(self, run: Run, tmp_path: Path) -> None:
        (tmp_path / "brief.j2").write_text("brief: {{ path }}\n", encoding="utf-8")
        app = sample({"templates": tmp_path, "help_template": "brief.j2"})
        asked = (["--help"], ["close", "--help"], ["invoice", "--help"], ["invoice", "show", "--help"])
        assert [run(app, *argv, env=WIDE)[2] for argv in asked] == [
            "brief: myapp\n",
            "brief: myapp close\n",
            "brief: myapp invoice\n",
            "brief: myapp invoice show\n",
        ]

    def test_a_sub_app_names_a_template_of_its_own(self, run: Run, tmp_path: Path) -> None:
        (tmp_path / "brief.j2").write_text("brief: {{ path }}\n", encoding="utf-8")
        (tmp_path / "invoice.j2").write_text("invoice: {{ path }}\n", encoding="utf-8")
        app = sample({"templates": tmp_path, "help_template": "brief.j2"}, {"help_template": "invoice.j2"})
        assert run(app, "--help", env=WIDE)[2] == "brief: myapp\n"
        assert run(app, "invoice", "--help", env=WIDE)[2] == "invoice: myapp invoice\n"
        assert run(app, "invoice", "show", "--help", env=WIDE)[2] == "invoice: myapp invoice show\n"

    def test_the_directories_of_the_nearest_app_are_searched_first(self, run: Run, tmp_path: Path) -> None:
        for name, text in (("root", "root: {{ path }}"), ("sub", "sub: {{ path }}")):
            (tmp_path / name / "output").mkdir(parents=True)
            (tmp_path / name / "output" / "help.txt.j2").write_text(text + "\n", encoding="utf-8")
        app = sample({"templates": tmp_path / "root"}, {"templates": tmp_path / "sub"})
        assert run(app, "--help", env=WIDE)[2] == "root: myapp\n"
        assert run(app, "invoice", "--help", env=WIDE)[2] == "sub: myapp invoice\n"

    def test_a_template_that_is_not_there_is_an_error(self, run: Run) -> None:
        code, _, out, err = run(sample({"help_template": "nope.j2"}), "--help", env=WIDE)
        assert (code, out) == (1, "")
        assert says(err, "error: the help template 'nope.j2' was not found")
        assert says(err, "hint: put it in a directory of App(..., templates=...)")

    def test_a_name_the_context_does_not_have_is_an_error(self, run: Run, tmp_path: Path) -> None:
        (tmp_path / "brief.j2").write_text("{{ nope }}\n", encoding="utf-8")
        code, _, out, err = run(sample({"templates": tmp_path, "help_template": "brief.j2"}), "--help", env=WIDE)
        assert (code, out) == (1, "")
        assert says(err, "error: the help template 'brief.j2': 'nope' is undefined")
