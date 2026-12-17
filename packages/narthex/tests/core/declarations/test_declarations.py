"""What an app declares: an input, and every shape there is."""

import dataclasses
import io
import json
from contextlib import suppress
from typing import Annotated, Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import App, Argument, CommandGroup, Field, Option, Settings, StartupError
from narthex.core.declarations.base import Shape
from narthex.core.declarations.command_hook import CommandHook, Outcome
from narthex.core.problems import LintAt
from narthex.core.rules import RuleSet
from tests.core.declarations.support import Ctx, Model, greet, tools

scenarios("core/declarations.feature")


class TestPositionalInputs:
    """A positional input has no default to put ``Field(...)`` in, so it declares itself in its annotation."""

    def declared(self) -> dict[str, Any]:
        app: App[Ctx] = App("probe", ctx=Ctx)

        @app.cmd
        def shout(
            word: Annotated[str, Field(convert=str.upper, help="What to shout", prompt="Word")],
            *,
            times: int = 1,
        ) -> str:
            """Shout a word."""
            return " ".join([word] * times)

        param: dict[str, Any] = app.ir()["commands"][0]["command"]["params"][0]
        return param

    def test_annotated_field_declares_a_positional(self) -> None:
        param = self.declared()
        assert (param["name"], param["type"], param["positional"], param["required"]) == ("word", "str", True, True)
        assert (param["help"], param["prompt"]) == ("What to shout", "Word")

    def test_its_converter_converts_and_refuses(self) -> None:
        app: App[Ctx] = App("probe", ctx=Ctx)

        def refuse(raw: str) -> str:
            if raw != "ok":
                raise ValueError(f"{raw!r} is not ok")
            return raw

        @app.cmd
        def echo(word: Annotated[str, Field(convert=refuse, help="Only ok")]) -> str:
            """Echo a word."""
            return word

        out, err = io.StringIO(), io.StringIO()
        assert app.invoke(["echo", "ok"], stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=".")[1] == ["ok"]
        code, records = app.invoke(["echo", "no"], stdout=io.StringIO(), stderr=err, stdin=io.StringIO(), env={}, cwd=".")
        assert (code, records) == (2, [])
        assert "invalid value for <word>: 'no' is not ok" in err.getvalue()

    def test_a_field_in_the_default_is_still_an_option(self) -> None:
        app: App[Ctx] = App("probe", ctx=Ctx)

        @app.cmd
        def echo(word: str = Field(convert=str.upper, help="What to echo")) -> str:
            """Echo a word."""
            return word

        param = app.ir()["commands"][0]["command"]["params"][0]
        assert (param["flag"], param["positional"], param["required"]) == ("--word", False, True)


def shapes() -> list[Shape]:
    """One of every shape: a command, a hook, a renderer, an input, a dependency, a return, a setting, a group, an app."""
    group = tools()
    settings: Settings[Model] = Settings(Model)
    app: App[Ctx] = App("demo", ctx=Ctx, settings=settings)
    app.include(group)
    command = group.declarations.commands[0]
    return [
        command,
        *command.inputs,
        *command.dependencies,
        command.returns,
        *group.declarations.hooks,
        *group.declarations.renderers,
        group,
        app,
        *settings.declarations(),
    ]


SHAPES = shapes()


class TestShapes:
    """A command, a hook, a renderer, an input, a dependency, a return, a setting, a group and an app."""

    @pytest.mark.parametrize("shape", SHAPES, ids=lambda shape: f"{shape.kind}:{getattr(shape, 'name', '')}")
    def test_every_shape_answers_the_same_questions(self, shape: Shape) -> None:
        assert isinstance(shape.problems(), list)
        assert shape.to_ir()["kind"] == shape.kind
        assert isinstance(shape.lint(RuleSet([]), LintAt(("demo",))), list)

    def test_every_kind_is_declared_once(self) -> None:
        assert sorted(shape.kind for shape in SHAPES) == ["app", "command", "dependency", "group", "hook", "input", "renderer", "return", "setting"]

    def test_a_function_shape_knows_where_it_is_declared(self) -> None:
        group: CommandGroup[Ctx] = CommandGroup("tools")

        @group.cmd
        def hello(ctx: Ctx) -> str:
            """Say hello."""
            return "hello"

        declared = "TestShapes.test_a_function_shape_knows_where_it_is_declared.<locals>.hello"
        facts = group.declarations.commands[0].to_ir(source=True)
        assert (facts["module"], facts["qualname"]) == (__name__, declared)
        assert facts["file"] == __file__
        assert "def hello(" in facts["source"]

    def test_a_shape_declares_itself_in_a_group(self) -> None:
        group: CommandGroup[Ctx] = CommandGroup("tools")

        def note(ctx: Ctx) -> None:
            """Say nothing."""

        hook = CommandHook(note, when="before")
        group.declare(hook)
        assert group.declarations.hooks == [hook]
        command = tools().declarations.commands[0]
        group.declare(command)
        group.declare(command)
        assert group.declarations.commands == [command, command]
        assert [str(problem) for problem in group.problems()] == ["command 'hello' is declared twice"]

    def test_a_problem_is_located_by_the_path_it_was_found_at(self) -> None:
        group: CommandGroup[Ctx] = CommandGroup("tools")

        @group.cmd
        def bad(*args: str) -> str:
            """Take what a handler may not."""
            return ""

        @group.before
        def early(outcome: Outcome) -> None:
            """Ask for what does not exist yet."""

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group)
        with pytest.raises(StartupError) as caught:
            app.tree()
        assert {problem.where: str(problem) for problem in caught.value.problems} == (
            {
                "demo tools bad": "demo tools bad: a handler may not take *args or **kwargs",
                "demo tools": "demo tools: before hook early: 'outcome' asks for the outcome, which does not exist yet",
            }
        )


@given('the app "probe" with the command "greet"', target_fixture="app")
def the_app_with_greet() -> App[Any]:
    app: App[Ctx] = App("probe", ctx=Ctx)
    app.cmd(greet)
    return app


@given('the app "probe" with the command "double", which takes a number', target_fixture="app")
def the_app_with_double() -> App[Any]:
    app: App[Ctx] = App("probe", ctx=Ctx)

    @app.cmd
    def double(number: int) -> int:
        """Double a number."""
        return number * 2

    return app


def declared(document: dict[str, Any], name: str) -> dict[str, Any]:
    """The descriptor of the command ``name`` in an IR document."""
    return next(item["command"] for item in document["commands"] if item["command"]["name"] == name)


@then(parsers.parse('the command "{name}" declares the input "{field}" with the default {default}'))
def the_command_declares_the_input(document: dict[str, Any], name: str, field: str, default: str) -> None:
    params = declared(document, name)["params"]
    assert next(item for item in params if item["name"] == field)["default"] == json.loads(default)


@then(parsers.parse('the command "{name}" depends on "{dependency}"'))
def the_command_depends_on(document: dict[str, Any], name: str, dependency: str) -> None:
    assert dependency in [item["name"] for item in declared(document, name)["depends"]]


@then(parsers.parse('the command "{name}" returns "{type}"'))
def the_command_returns(document: dict[str, Any], name: str, type: str) -> None:
    assert declared(document, name)["returns"]["type"] == type


class TestTheThreeNames:
    """``Option`` and ``Argument`` say the position they declare; ``Field`` fits either, and a settings model."""

    def app_with(self, defn: Any) -> App[Ctx]:
        app: App[Ctx] = App("probe", ctx=Ctx)
        app.cmd(defn)
        return app

    def command_of(self, defn: Any) -> Any:
        """The declaration the app made of ``defn``; it is keyed by the function's own name."""
        node = next(iter(self.app_with(defn).tree().commands.values()))
        return node.command

    def problems_of(self, defn: Any) -> list[str]:
        command = self.command_of(defn)
        return [problem.message for problem in command.problems()] if command is not None else []

    def test_option_for_an_option_is_accepted(self) -> None:
        def close(ctx: Ctx, *, force: bool = Option(False)) -> None:
            """Close something."""

        assert self.problems_of(close) == []

    def test_argument_for_an_argument_is_accepted(self) -> None:
        def close(ctx: Ctx, month: Annotated[str, Argument(prompt="Month")]) -> None:
            """Close a month."""

        assert self.problems_of(close) == []

    def test_option_written_for_a_positional_is_refused_and_names_argument(self) -> None:
        def close(ctx: Ctx, month: Annotated[str, Option(prompt="Month")]) -> None:
            """Close a month."""

        with pytest.raises(StartupError) as caught:
            self.app_with(close).tree()
        assert "Option(...) declares a value typed after 'month', but 'month' would be positional: use Argument" in str(caught.value)

    def test_argument_written_for_an_option_is_refused_and_names_option(self) -> None:
        def close(ctx: Ctx, *, force: bool = Argument(False)) -> None:
            """Close something."""

        with pytest.raises(StartupError) as caught:
            self.app_with(close).tree()
        assert "Argument(...) declares a value typed by position, but 'force' would be --force: use Option" in str(caught.value)

    def test_field_still_fits_a_handler(self) -> None:
        def close(ctx: Ctx, *, force: bool = Field(False, help="Close it even so")) -> None:
            """Close something."""

        assert self.problems_of(close) == []

    def test_the_names_are_classes_and_keep_dataclass_field_behavior(self) -> None:
        declarations: tuple[Any, ...] = (Option, Argument, Field)
        for declaration in declarations:
            assert isinstance(declaration, type)
            marker = declaration()
            assert marker.__class__ is declaration
            assert isinstance(marker, dataclasses.Field)

    def test_the_names_are_in_the_public_api(self) -> None:
        import narthex

        assert {"Option", "Argument", "Field"} <= set(narthex.__all__)

    def test_an_input_says_which_name_declared_it(self) -> None:
        def close(ctx: Ctx, month: Annotated[str, Argument()], *, force: bool = Option(False)) -> None:
            """Close a month."""

        command = self.command_of(close)
        assert [(item.name, item.declared) for item in command.inputs] == [("month", "Argument"), ("force", "Option")]


class TestASettingsModel:
    """A settings model declares its fields with ``Field``; the two handler names are refused there."""

    def test_a_field_is_what_a_settings_model_uses(self) -> None:
        @dataclasses.dataclass
        class Model:
            token: str = Field("", secret=True)

        assert Settings(Model).problems() == []

    def test_option_in_a_settings_model_is_refused(self) -> None:
        @dataclasses.dataclass
        class Model:
            token: str = Option("", secret=True)

        problems = [problem.message for problem in Settings(Model).problems()]
        assert problems == ["settings: Model.token is declared with Option(...), which is for a handler input; a settings model uses Field(...)"]

    def test_argument_in_a_settings_model_is_refused(self) -> None:
        @dataclasses.dataclass
        class Model:
            token: str = Argument("")

        problems = [problem.message for problem in Settings(Model).problems()]
        assert problems == ["settings: Model.token is declared with Argument(...), which is for a handler input; a settings model uses Field(...)"]


# --- the scenarios of the three names ---------------------------------------------


@given('the app "probe" with a command that takes an Argument and an Option', target_fixture="app")
def the_app_with_an_argument_and_an_option() -> App[Any]:
    app: App[Any] = App("probe")

    @app.cmd
    def shout(
        word: Annotated[str, Argument(convert=str.upper)],
        *,
        loud: bool = Option(False, help="Shout twice"),
    ) -> str:
        """Shout a word."""
        return f"{word}!" if not loud else f"{word}!!"

    return app


@given("an app whose command declares a positional with Option", target_fixture="app")
def the_app_with_a_misplaced_option() -> App[Any]:
    failing: App[Any] = App("probe")

    @failing.cmd
    def shout(word: Annotated[str, Option()]) -> str:
        """Shout a word."""
        return word

    return failing


@given("an app whose command declares an option with Argument", target_fixture="app")
def the_app_with_a_misplaced_argument() -> App[Any]:
    failing: App[Any] = App("probe")

    @failing.cmd
    def shout(*, force: bool = Argument(False)) -> str:
        """Shout."""
        return str(force)

    return failing


@when("I ask for its tree")
def i_ask_for_its_tree(app: App[Any]) -> None:
    """The tree is built on demand; asking for it is what finds a misplaced declaration."""
    with suppress(StartupError):
        app.tree()


@then(parsers.parse('the declaration fails saying "{text}"'))
def the_declaration_fails(app: App[Any], text: str) -> None:
    with pytest.raises(StartupError) as caught:
        app.tree()
    assert text in str(caught.value)


@given("a settings model whose field is declared with Option", target_fixture="settings")
def a_settings_model_with_an_option() -> Settings[Any]:
    @dataclasses.dataclass
    class Model:
        token: str = Option("", secret=True)

    return Settings(Model)


@then(parsers.parse('the settings say "{text}"'))
def the_settings_say(settings: Settings[Any], text: str) -> None:
    assert any(text in problem.message for problem in settings.problems())
