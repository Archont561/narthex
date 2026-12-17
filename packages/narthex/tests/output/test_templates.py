"""Renderer functions can render templates or write custom text.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, AppContext, CommandGroup, NarthexError
from narthex.output.template import TemplateRenderer
from tests.support import Result, says

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from narthex.output.ports import Output
    from tests.support import Run

scenarios("output/templates.feature")

WIDE = {"COLUMNS": "200"}
"""A terminal wide enough for a message to stay on one line, so that an error is pinned by its text."""

NARROW = {"COLUMNS": "40"}
"""A terminal forty columns wide: what a scenario is pinned on unless it says otherwise."""

SMALL = {"COLUMNS": "20"}
"""A terminal twenty columns wide: a box a template draws hugs its text, and a rule is one short line."""

INVOICE = """{{ out.table(["item", "qty"], value.lines, caption="Invoice (" ~ value.name ~ ": " ~ value.total ~ ")") }}
"""
"""The template of an invoice: its heading is the table's own caption, the row above the header."""

BLOCKS = """{{ out.rule("Blocks") }}
{{ out.columns(["one", "two"]) }}
{{ out.align("centre", where="center", width=20) }}
{{ out.markdown("- a") }}
{{ out.syntax("x = 1", lexer="python") }}
{{ out.tree({"a": 1}) }}
"""
"""A template that asks the output for every block it offers."""


@dataclass
class Invoice:
    """What a command returns: a record whose text view is a template."""

    name: str
    total: int
    lines: list[list[Any]]


def invoice_renderer(template: str = "invoice.txt.j2") -> Callable[[AppContext[Any], Invoice], str]:
    """A renderer function that delegates its text view to ``template``."""

    def render_invoice(ctx: AppContext[Any], value: Invoice) -> str:
        return ctx.render_template(template, value=value)

    return render_invoice


def blocks_renderer(ctx: AppContext[Any], value: str) -> str:
    """Render a string with the blocks template."""
    return ctx.render_template("blocks.txt.j2", value=value)


class Stub:
    """An output that draws no block: the templates of these tests are only asked to be found and rendered."""

    def for_terminal(self, terminal: Any) -> Stub:
        return self


def with_template(tmp_path: Path, text: str = INVOICE, name: str = "invoice.txt.j2") -> App[Any]:
    """An app whose template directories are ``tmp_path``, with ``text`` written there under ``name``."""
    (tmp_path / name).write_text(text, encoding="utf-8")
    return App("demo", templates=tmp_path)


def invoicing(app: App[Any]) -> None:
    """Declare ``show`` and ``many`` on ``app``: an invoice, and a list of two."""

    @app.cmd
    def show() -> Invoice:
        """Show one invoice."""
        return Invoice("a-1", 12, [["x", 1], ["y", 2]])

    @app.cmd
    def many() -> list[Invoice]:
        """Show two invoices."""
        return [Invoice("a-1", 12, [["x", 1]]), Invoice("b-2", 3, [["y", 2]])]


@given('the app "demo" with a renderer function that writes an invoice', target_fixture="app")
def the_app_with_a_template(tmp_path: Path) -> App[Any]:
    app = with_template(tmp_path)
    app.renderer(Invoice)(invoice_renderer())
    invoicing(app)
    return app


@given('the app "demo" with a renderer function that names a missing template', target_fixture="app")
def the_app_with_a_missing_template(tmp_path: Path) -> App[Any]:
    app = with_template(tmp_path)
    app.renderer(Invoice)(invoice_renderer("missing.txt.j2"))
    invoicing(app)
    return app


@given('the app "demo" with two renderer functions for one shape', target_fixture="app")
def the_app_with_two_templates(tmp_path: Path) -> App[Any]:
    app = with_template(tmp_path)
    app.renderer(Invoice)(invoice_renderer())
    app.renderer(Invoice)(invoice_renderer())
    invoicing(app)
    return app


@given('the app "demo" with a group renderer function that writes an invoice', target_fixture="app")
def the_app_with_a_group_template(tmp_path: Path) -> App[Any]:
    app = with_template(tmp_path)
    group: CommandGroup[Any] = CommandGroup("tools", help="Things to do.")
    group.renderer(Invoice)(invoice_renderer())

    @group.cmd
    def one() -> Invoice:
        """One invoice."""
        return Invoice("g-1", 7, [["z", 9]])

    app.include(group)
    return app


@given('the app "demo" with a renderer function that asks a template for every block', target_fixture="app")
def the_app_with_every_block(tmp_path: Path) -> App[Any]:
    app = with_template(tmp_path, BLOCKS, "blocks.txt.j2")
    app.renderer(str)(blocks_renderer)

    @app.cmd
    def blocks() -> str:
        """Ask the output for every block."""
        return "x"

    return app


@when(parsers.parse('I run "{command}"'), target_fixture="result")
def i_run(run: Run, app: App[Any], command: str) -> Result:
    return Result(*run(app, *command.split(), env=NARROW, interactive=True))


@when(parsers.parse('I run "{command}" on a small terminal'), target_fixture="result")
def i_run_on_a_small_terminal(run: Run, app: App[Any], command: str) -> Result:
    """A box is as wide as the text it wraps, not as wide as a terminal that has room to spare."""
    return Result(*run(app, *command.split(), env=SMALL, interactive=True))


@when(parsers.parse('I run "{command}" on a wide terminal'), target_fixture="result")
def i_run_wide(run: Run, app: App[Any], command: str) -> Result:
    return Result(*run(app, *command.split(), env=WIDE, interactive=True))


@then(parsers.parse('the output does not contain "{text}"'))
def the_output_does_not_contain(result: Result, text: str) -> None:
    """A stretch of the output, character for character absent: the other half of pinning what a row is."""
    assert text not in result.out


class TestRendererFunctions:
    """Every renderer is a function; it can call a template or return custom text."""

    def test_a_renderer_function_is_registered_in_the_ir(self, tmp_path: Path) -> None:
        app = with_template(tmp_path)
        function = invoice_renderer()

        assert app.renderer(Invoice)(function) is function

        renderer = app.ir()["renderers"][0]
        assert renderer["kind"] == "renderer"
        assert renderer["name"] == "Invoice"
        assert renderer["module"] == __name__
        assert renderer["qualname"].endswith("invoice_renderer.<locals>.render_invoice")
        assert renderer["returns"]["type"] == "str"
        assert "template" not in renderer

    def test_a_decorated_renderer_can_return_custom_text(self, tmp_path: Path) -> None:
        app = with_template(tmp_path)

        @app.renderer(Invoice)
        def invoice(ctx: AppContext[Any], value: Invoice) -> str:
            """An invoice as one line."""
            return f"{value.name}: {value.total}"

        invoicing(app)
        out = io.StringIO()
        code, _ = app.invoke(["show"], stdout=out, stderr=io.StringIO(), stdin=io.StringIO(), env=WIDE, cwd=".")
        assert (code, out.getvalue()) == (0, "a-1: 12\n")

    def test_a_renderer_function_can_render_a_template_with_extra_values(self, tmp_path: Path) -> None:
        app = with_template(tmp_path, "{{ prefix }}: {{ value.name }}", "prefixed.txt.j2")

        @app.renderer(Invoice)
        def invoice(ctx: AppContext[Any], value: Invoice) -> str:
            """Render the invoice with a prefix chosen by the function."""
            return ctx.render_template("prefixed.txt.j2", value=value, prefix="Invoice")

        invoicing(app)
        out, error = io.StringIO(), io.StringIO()
        code, _ = app.invoke(["show"], stdout=out, stderr=error, stdin=io.StringIO(), env=WIDE, cwd=".")
        assert (code, out.getvalue()) == (0, "Invoice: a-1\n"), error.getvalue()

    def test_templates_are_not_registered_without_a_renderer_function(self, tmp_path: Path) -> None:
        app = with_template(tmp_path)
        with pytest.raises(TypeError):
            app.renderer(Invoice, **{"template": "invoice.txt.j2"})

    def test_a_template_that_uses_a_name_it_was_not_given_says_so(self, tmp_path: Path) -> None:
        app = with_template(tmp_path, "{{ value.missing }}", "broken.txt.j2")
        app.renderer(Invoice)(invoice_renderer("broken.txt.j2"))
        invoicing(app)
        error = io.StringIO()
        code, _ = app.invoke(["show"], stdout=io.StringIO(), stderr=error, stdin=io.StringIO(), env=WIDE, cwd=".")
        assert code == 1
        said = " ".join(error.getvalue().split())
        assert "the renderer template 'broken.txt.j2':" in said
        assert "has no attribute 'missing'" in said


class TestTemplateEnvironment:
    """One environment per invocation: built when the first template is rendered, and kept after that."""

    def test_the_environment_is_built_on_the_first_render_and_then_kept(self, tmp_path: Path) -> None:
        (tmp_path / "plain.txt.j2").write_text("hi\n", encoding="utf-8")
        templates = TemplateRenderer([tmp_path])
        assert templates.environment is None
        assert templates.render("plain.txt.j2", value=None, ctx=None, out=cast("Output", Stub())) == "hi"
        environment = templates.environment
        assert environment is not None
        assert templates.render("plain.txt.j2", value=None, ctx=None, out=cast("Output", Stub())) == "hi"
        assert templates.environment is environment

    def test_a_template_is_not_found_without_a_directory_that_has_it(self, tmp_path: Path) -> None:
        with pytest.raises(NarthexError, match="the renderer template 'plain.txt.j2' was not found"):
            TemplateRenderer([tmp_path]).render("plain.txt.j2", value=None, ctx=None, out=cast("Output", Stub()))


def test_a_template_of_a_group_is_found_through_the_app_that_mounted_it(tmp_path: Path) -> None:
    app = with_template(tmp_path)
    group: CommandGroup[Any] = CommandGroup("tools", help="Things to do.")
    group.renderer(Invoice)(invoice_renderer())

    @group.cmd
    def one() -> Invoice:
        """One invoice."""
        return Invoice("g-1", 7, [["z", 9]])

    app.include(group)
    out = io.StringIO()
    code, _ = app.invoke(["tools", "one"], stdout=out, stderr=io.StringIO(), stdin=io.StringIO(), env=NARROW, cwd=".")
    assert code == 0
    assert says(out.getvalue(), "Invoice (g-1: 7)")
