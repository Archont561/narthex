"""Command groups: what a group declares, and how the built-in groups are mounted.

Run from the project root::

    pytest
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from narthex import Agent, App, AppContext, CommandGroup, Depends, Field, Outcome, Settings, StartupError
from narthex.agents.commands import agents_group
from narthex.settings.commands import config_group
from narthex.shell.commands import shell_group

if TYPE_CHECKING:
    from tests.support import Run


class Ctx(AppContext[Any]):
    """The context of the throwaway apps below."""


resolved: list[str] = []
"""The commands whose dependency was resolved, in order."""


def get_prefix(ctx: Ctx) -> str:
    """A dependency of the group below."""
    resolved.append(ctx.command)
    return "hello"


def tools(seen: list[str]) -> CommandGroup[Ctx]:
    """A group that is not an app: one command with a dependency and an input, a renderer and both hooks."""
    group: CommandGroup[Ctx] = CommandGroup("tools", help="Things to do.")

    @group.cmd
    def greet(ctx: Ctx, name: str, prefix: str = Depends(get_prefix), *, loud: bool = Field(False, help="Shout")) -> str:
        """Greet someone."""
        seen.append("handler")
        text = f"{prefix} {name}"
        return text.upper() if loud else text

    @group.cmd
    def info(ctx: Ctx) -> dict[str, Any]:
        """What the group is."""
        return {"group": ctx.command}

    @group.renderer(dict[str, Any])
    def mapping(ctx: Ctx, value: dict[str, Any]) -> str:
        return "{" + ", ".join(f"{key}={value[key]}" for key in value) + "}"

    @group.before
    def note(ctx: Ctx) -> None:
        seen.append("before")

    @group.after
    def done(ctx: Ctx, outcome: Outcome) -> None:
        seen.append(f"after:{outcome.exit_code}")

    return group


def mounted(group: CommandGroup[Any]) -> dict[str, Any]:
    """The IR of ``group`` as the only sub-app of a bare app."""
    app: App[Any] = App("demo")
    app.include(group, name="sub")
    return dict(app.ir()["apps"][0])


@dataclass
class Model:
    """A settings model with one field, enough to mount ``config``."""

    url: str = "https://example.test"


class TestDeclarations:
    @pytest.fixture(autouse=True)
    def _resolved(self) -> None:
        """No command has had its dependency resolved yet."""
        resolved.clear()

    def test_an_app_is_a_command_group(self) -> None:
        assert isinstance(App("demo"), CommandGroup)

    def test_a_group_needs_no_app_of_its_own(self, run: Run) -> None:
        seen: list[str] = []
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(tools(seen))
        code, records, out, err = run(app, "tools", "greet", "world", "--loud")
        assert (code, out, err) == (0, "HELLO WORLD\n", "")
        assert records == ["HELLO WORLD"]
        assert seen == ["before", "handler", "after:0"]
        assert resolved == ["demo tools greet"]

    def test_a_group_is_declared_once_and_mounted_twice(self, run: Run) -> None:
        group: CommandGroup[Ctx] = CommandGroup("report")

        @group.cmd
        def total(ctx: Ctx, value: int) -> int:
            """Double a number."""
            return value * 2

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group)
        app.include(group, name="double")
        assert run(app, "report", "total", "3")[2] == "6\n"
        assert run(app, "double", "total", "3")[2] == "6\n"

    def test_a_group_may_be_a_command_itself(self, run: Run) -> None:
        group: CommandGroup[Ctx] = CommandGroup("tools", help="Things to do.")

        @group.cmd("")
        def index(ctx: Ctx) -> dict[str, Any]:
            """What the group is."""
            return {"group": ctx.command}

        @group.cmd
        def other(ctx: Ctx) -> str:
            """Something else."""
            return "other"

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group)
        code, records, out, _ = run(app, "tools")
        assert (code, records, out) == (0, [{"group": "demo tools"}], "group: demo tools\n")

    def test_the_renderers_of_a_group_are_used(self, run: Run) -> None:
        seen: list[str] = []
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(tools(seen))
        assert run(app, "tools", "greet", "world")[2] == "hello world\n"
        assert run(app, "tools", "info")[2] == "{group=demo tools info}\n"

    def test_an_override_reaches_the_dependency_of_a_group(self, run: Run) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(tools([]))
        app.dependency_overrides[get_prefix] = lambda: "hi"
        assert run(app, "tools", "greet", "world")[2] == "hi world\n"
        assert resolved == []
        app.dependency_overrides.clear()
        assert run(app, "tools", "greet", "world")[2] == "hello world\n"
        assert resolved == ["demo tools greet"]

    def test_the_declaration_errors_of_a_group_are_startup_errors(self, run: Run) -> None:
        group: CommandGroup[Ctx] = CommandGroup("tools")

        @group.cmd("same")
        def first(ctx: Ctx) -> str:
            """One."""
            return "one"

        @group.cmd("same")
        def second(ctx: Ctx) -> str:
            """Two."""
            return "two"

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group)
        code, _, out, err = run(app, "tools", "same")
        assert (code, out) == (1, "")
        assert "demo tools: command 'same' is declared twice" in err

    @pytest.mark.parametrize(
        "name",
        [
            pytest.param("config", id="config"),
            pytest.param("agents", id="agents"),
            pytest.param("shell", id="shell"),
        ],
    )
    def test_a_group_may_not_take_a_reserved_name(self, run: Run, name: str) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(CommandGroup(name))
        code, _, _, err = run(app, name)
        assert code == 1
        assert f"demo: the name {name!r} is reserved" in err


class TestBuiltins:
    @pytest.mark.parametrize(
        "group",
        [
            pytest.param(config_group(), id="config"),
            pytest.param(agents_group(), id="agents"),
            pytest.param(shell_group(), id="shell"),
        ],
    )
    def test_the_builtin_groups_are_plain_groups(self, group: CommandGroup[Any]) -> None:
        assert type(group) is CommandGroup
        assert group.mcp is False
        assert group.builtin is True

    def test_the_builtin_groups_declare_their_commands(self) -> None:
        assert [command["name"] for command in mounted(config_group())["commands"]] == ["path", "list", "get", "set", "init"]
        assert [command["name"] for command in mounted(agents_group())["commands"]] == ["mcp", "skill"]
        shell = mounted(shell_group())
        summary = shell["command"]["summary"].split("\n", 1)[0]
        assert summary == "An interactive session, and the completion scripts for bash, zsh, fish and PowerShell."
        assert [command["name"] for command in shell["commands"]] == ["completion", "completions", "install", "uninstall"]

    def test_the_builtins_of_an_app_follow_what_it_has(self) -> None:
        assert [app["name"] for app in App("demo").ir()["apps"]] == ["shell"]
        assert [app["name"] for app in App("demo", agent=Agent()).ir()["apps"]] == ["agents", "shell"]
        assert [app["name"] for app in App("demo", settings=Settings(Model)).ir()["apps"]] == ["config", "shell"]

    def test_the_builtin_commands_are_marked_in_the_ir(self) -> None:
        for app in App("demo", agent=Agent()).ir()["apps"]:
            for command in app["commands"]:
                assert command["command"]["builtin"] is True, command["name"]
            if app["command"] is not None:
                assert app["command"]["builtin"] is True

    def test_a_declaration_error_is_a_startup_error(self) -> None:
        with pytest.raises(StartupError):
            App("demo", ctx=int).ir()  # type: ignore[type-var]


class TestFlattening:
    def test_a_flattened_group_disappears_from_the_tree_and_ir(self, run: Run) -> None:
        group: CommandGroup[Ctx] = CommandGroup("admin", help="Maintenance.")
        seen: list[str] = []

        @group.cmd
        def prune(ctx: Ctx, days: int) -> str:
            """Prune old rows."""
            return f"pruned {days}"

        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.before
        def root_hook(ctx: Ctx) -> None:
            seen.append(ctx.command)

        app.include(group, flatten=True)
        tree = app.tree()
        assert "admin" not in tree.apps
        assert tree.commands["prune"].path == ("demo", "prune")
        assert tree.commands["prune"].chain == (app,)
        code, records, out, err = run(app, "prune", "7")
        assert (code, records, out, err) == (0, ["pruned 7"], "pruned 7\n", "")
        assert seen == ["demo prune"]

        ir = app.ir()
        assert [command["name"] for command in ir["commands"]] == ["prune"]
        assert "admin" not in [child["name"] for child in ir["apps"]]
        assert "Maintenance." not in str(ir)

    def test_flattening_keeps_named_children_and_recursively_flattens_opted_in_children(self) -> None:
        namespace: CommandGroup[Ctx] = CommandGroup("admin")
        reports: CommandGroup[Ctx] = CommandGroup("reports")
        actions: CommandGroup[Ctx] = CommandGroup("actions")

        @reports.cmd
        def total(ctx: Ctx) -> int:
            """Count reports."""
            return 3

        @actions.cmd
        def clean(ctx: Ctx) -> str:
            """Clean old records."""
            return "cleaned"

        namespace.include(reports)
        namespace.include(actions, flatten=True)
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(namespace, flatten=True)

        tree = app.tree()
        assert "admin" not in tree.apps
        assert tree.apps["reports"].path == ("demo", "reports")
        assert tree.commands["clean"].path == ("demo", "clean")
        ir = app.ir()
        assert [command["name"] for command in ir["commands"]] == ["clean"]
        assert [child["name"] for child in ir["apps"]] == ["reports", "shell"]

    def test_a_flattened_group_cycle_is_a_startup_error(self) -> None:
        namespace: CommandGroup[Ctx] = CommandGroup("namespace")
        namespace.include(namespace, flatten=True)
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(namespace, flatten=True)

        with pytest.raises(StartupError) as caught:
            app.tree()
        assert any("flattened group 'namespace' includes itself" in problem.message for problem in caught.value.problems)

    def test_flattened_name_collisions_are_startup_errors(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)

        @app.cmd
        def status(ctx: Ctx) -> str:
            """Report status."""
            return "parent"

        flat: CommandGroup[Ctx] = CommandGroup("flat")

        def flat_status(ctx: Ctx) -> str:
            """Report the flattened status."""
            return "flat"

        flat.cmd("status")(flat_status)

        app.include(flat, flatten=True)
        with pytest.raises(StartupError) as caught:
            app.tree()
        conflict = next(problem.message for problem in caught.value.problems if "conflicts after flattening" in problem.message)
        assert "status" in conflict
        assert ".status" in conflict
        assert ".flat_status" in conflict

    def test_duplicate_commands_inside_a_flattened_group_name_both_declarations(self) -> None:
        group: CommandGroup[Ctx] = CommandGroup("flat")

        @group.cmd("status")
        def first_status(ctx: Ctx) -> str:
            """First status command."""
            return "first"

        @group.cmd("status")
        def second_status(ctx: Ctx) -> str:
            """Second status command."""
            return "second"

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group, flatten=True)
        with pytest.raises(StartupError) as caught:
            app.tree()
        conflict = next(problem.message for problem in caught.value.problems if "conflicts after flattening" in problem.message)
        assert ".first_status" in conflict
        assert ".second_status" in conflict
        assert not any(problem.message == "command 'status' is declared twice" for problem in caught.value.problems)

    def test_flattened_sub_apps_colliding_with_siblings_name_both_mounts(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(CommandGroup("reports"))
        namespace: CommandGroup[Ctx] = CommandGroup("admin")
        namespace.include(CommandGroup("reports"))
        app.include(namespace, flatten=True)

        with pytest.raises(StartupError) as caught:
            app.tree()
        conflict = next(problem.message for problem in caught.value.problems if "mounted twice" in problem.message)
        assert "group 'demo'" in conflict
        assert "flattened group 'admin'" in conflict

    def test_flattened_commands_cannot_shadow_sub_apps(self) -> None:
        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(CommandGroup("reports"))
        flat: CommandGroup[Ctx] = CommandGroup("flat")

        @flat.cmd("reports")
        def report(ctx: Ctx) -> str:
            """Report."""
            return "report"

        app.include(flat, flatten=True)
        with pytest.raises(StartupError) as caught:
            app.tree()
        assert any("reports" in problem.message and "both a command and a sub-app" in problem.message for problem in caught.value.problems)

    @pytest.mark.parametrize("feature", ["own command", "hooks", "renderers", "MCP policy", "App subclass"])
    def test_flattening_requires_a_plain_namespace_group(self, feature: str) -> None:
        if feature == "App subclass":
            group: CommandGroup[Ctx] = App("namespace", ctx=Ctx)
        else:
            group = CommandGroup("namespace", mcp=False if feature == "MCP policy" else None)
        if feature == "own command":

            @group.cmd("")
            def index(ctx: Ctx) -> str:
                """The group's own command."""
                return "index"

        elif feature == "hooks":

            @group.before
            def note(ctx: Ctx) -> None:
                """A group hook."""

        elif feature == "renderers":

            @group.renderer(dict[str, Any])
            def render(ctx: Ctx, value: dict[str, Any]) -> str:
                """A group renderer."""
                return str(value)

        app: App[Ctx] = App("demo", ctx=Ctx)
        app.include(group, flatten=True)
        with pytest.raises(StartupError) as caught:
            app.tree()
        assert any("flattened group 'namespace'" in problem.message for problem in caught.value.problems)
