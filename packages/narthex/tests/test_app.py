"""The services of an app, and what running one answers.

Run from the project root::

    pytest

The features under ``features/app`` say what an app is made of: the services it
has, how a command takes one, and what ``invoke``, ``ainvoke`` and ``run``
answer.
"""

from __future__ import annotations

import asyncio
import io
import json
import shlex
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from narthex import (
    Agent,
    App,
    AppContext,
    CommandGroup,
    Depends,
    NarthexError,
    Secret,
    Settings,
    Shell,
    ShellKind,
    get_agent,
    get_host,
    get_settings,
    get_shell,
)
from narthex.output.rich import RichOutput
from narthex.runtime.ports import Host
from narthex.shell.models import Completion
from tests.expressions import evaluate_expression
from tests.support import Result

if TYPE_CHECKING:
    from pathlib import Path

scenarios("app/services.feature")
scenarios("app/invoke.feature")
scenarios("app/secret.feature")


# The steps of core/secret.feature: a secret input is read once, and printed as the mask.


@given(parsers.parse('the app "demo" with a command that takes a secret port'), target_fixture="app")
def the_app_with_a_secret_port() -> App[Any]:
    app: App[Any] = App("demo")

    @app.cmd
    def port(token: Secret[int]) -> dict[str, Any]:
        """Take a port as a secret."""
        return {"port": token.expose(), "kind": type(token.expose()).__name__}

    return app


@given(parsers.parse('the app "demo" with a command that returns its secret'), target_fixture="app")
def the_app_that_returns_its_secret() -> App[Any]:
    app: App[Any] = App("demo")

    @app.cmd
    def deploy(token: Secret[str]) -> dict[str, Any]:
        """Deploy, and return the secret it was given."""
        return {"token": token}

    return app


@given(parsers.parse('the app "demo" with a command that has a secret default'), target_fixture="app")
def the_app_with_a_secret_default() -> App[Any]:
    app: App[Any] = App("demo")

    @app.cmd
    def deploy(token: Secret[str] = Secret("canary-default")) -> None:
        """Deploy with a token nobody read."""

    return app


@dataclass
class Model:
    """A settings model with one field."""

    url: str = "https://example.test"


@dataclass
class Other:
    """A second settings model."""

    only: str = "other"


class FakeShell(Shell):
    """A shell service that writes its own scripts."""

    def script(self, kind: ShellKind, app: str, *, overrides: Sequence[Path] = ()) -> str:
        return f"# {kind.value} script for {app}"


class FakeAgent(Agent):
    """An agent service with a skill document of its own."""

    def skill(self, root: App[Any]) -> str:
        return f"# {root.name} for agents"


class Completing(Shell):
    """A shell service that completes the words it was made with, and asks for a file."""

    def __init__(self, candidates: list[tuple[str, str]]) -> None:
        self.candidates = candidates

    def complete(self, root: App[Any], words: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> Completion:
        return Completion(self.candidates, ":file")


#: What an example of the features may name: a Python expression over the services of the tests.
NAMED = {"settings": Settings(Model), "agent": Agent(), "shell": Shell()}


def evaluate(text: str) -> Any:
    """What an example says: ``settings``, ``agent`` or ``shell``."""
    return evaluate_expression(text, NAMED)


def services_app(name: str, services: str) -> App[Any]:
    """The app ``name`` with the services a feature says it has: settings, an agent, or nothing."""
    return App(
        name,
        settings=Settings(Model) if "settings" in services else None,
        agent=Agent() if "agent" in services else None,
    )


# The services of an app: what each owns, what an app mounts, and how a command takes one.


@then("the record holds a secret the command may read")
def the_record_holds_a_secret(result: Result) -> None:
    """In-process the record keeps the ``Secret`` itself; only what is written is the mask."""
    assert isinstance(result.records[0]["token"], Secret)


@when(parsers.parse("I ask {service} for its command group"), target_fixture="group")
def i_ask_a_service_for_its_command_group(service: str) -> CommandGroup[Any]:
    group: CommandGroup[Any] = evaluate(service).group()
    return group


@then(parsers.parse('the group is called "{name}"'))
def the_group_is_called(group: CommandGroup[Any], name: str) -> None:
    assert group.name == name


@given(parsers.parse('the app "{name}" has {services}'), target_fixture="app")
def the_app_has_services(name: str, services: str) -> App[Any]:
    return services_app(name, services)


@given(parsers.parse('the app "demo" with a sub-app "sub"'), target_fixture="app")
def the_app_with_a_sub_app() -> App[Any]:
    """A root app whose only command sits under a sub-app, so the root itself has none."""
    app: App[Any] = App("demo", help="A demo app.")
    sub: App[Any] = App("sub")
    app.include(sub)

    @sub.cmd
    def total() -> dict[str, Any]:
        """Add up."""
        return {"amount": 10, "tax": 2, "total": 12}

    return app


@then(parsers.parse('the output is one JSON object whose "asked" is {asked}'))
def the_output_is_one_json_object(result: Result, asked: str) -> None:
    """Under --json a help answer is a document, not the text a human reads."""
    body = json.loads(result.out)  # raises if it is the help text
    assert body["help"]["asked"] is (asked == "true")


@then(parsers.parse('the JSON lists the command "{name}" under "{node}"'))
def the_json_lists_the_command(result: Result, name: str, node: str) -> None:
    body = json.loads(result.out)
    assert body["help"]["node"][-1] == node
    assert name in body["help"]["commands"]


@then(parsers.parse('its sub-apps are "{names}"'))
def its_sub_apps_are(document: dict[str, Any], names: str) -> None:
    assert [item["name"] for item in document["apps"]] == [name.strip() for name in names.split(",")]


@then("its shell service is a Shell")
def its_shell_service_is_a_shell(app: App[Any]) -> None:
    assert isinstance(app.shell, Shell)


@then("its output is a RichOutput")
def its_output_is_a_rich_output(app: App[Any]) -> None:
    assert isinstance(app.output, RichOutput)


@then("a new context is an AppContext")
def a_new_context_is_an_app_context(app: App[Any]) -> None:
    assert type(app.new_context()) is AppContext


@given(parsers.parse('the command "{name}", which names the services it is given'))
def the_command_which_names_the_services(app: App[Any], name: str) -> None:
    @app.cmd(name=name)
    def show(
        ctx: AppContext[Any],
        settings: Settings[Any] = Depends(get_settings),
        agent: Agent = Depends(get_agent),
        shell: Shell = Depends(get_shell),
    ) -> str:
        """Name the three services."""
        return f"{settings.model.__name__} {agent.name or ctx.app.name} {type(shell).__name__}"


@given("its agent service is replaced with a fake one")
def its_agent_service_is_replaced_with_a_fake_one(app: App[Any]) -> None:
    app.dependency_overrides[get_agent] = lambda: FakeAgent()


@given("its shell service is replaced with a fake one")
def its_shell_service_is_replaced_with_a_fake_one(app: App[Any]) -> None:
    app.dependency_overrides[get_shell] = lambda: FakeShell()


@given("its settings service is replaced with another one")
def its_settings_service_is_replaced_with_another_one(app: App[Any]) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(Other)


@given(parsers.parse('the app "{name}" with a shell service of its own'), target_fixture="app")
def the_app_with_a_shell_service_of_its_own(name: str) -> App[Any]:
    return App(name, shell=FakeShell())


@given(parsers.parse('the app "{name}" with a shell service that completes:'), target_fixture="app")
def the_app_with_a_shell_service_that_completes(name: str, datatable: list[list[str]]) -> App[Any]:
    _, *rows = datatable
    return App(name, shell=Completing([(word, description) for word, description in rows]))


@given(parsers.parse('the app "{name}" with the command "{command}", which counts the streams of its host'), target_fixture="app")
def the_app_with_a_command_that_counts_the_streams_of_its_host(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def streams(host: Host = Depends(get_host)) -> int:
        """How many streams the host has."""
        return len(getattr(host, "streams", ()))

    return app


# Running an app: what a command line answers, and what is written for a human.


@when(parsers.parse('the app runs "{command}"'), target_fixture="result")
def the_app_runs(capsys: pytest.CaptureFixture[str], app: App[Any], command: str) -> Result:
    with pytest.raises(SystemExit) as caught:
        app.run(shlex.split(command))
    captured = capsys.readouterr()
    code = caught.value.code
    assert isinstance(code, int)
    return Result(code, [], captured.out, captured.err)


@when(parsers.parse('I run "{command}" on the event loop'), target_fixture="result")
def i_run_on_the_event_loop(app: App[Any], command: str) -> Result:
    out, err = io.StringIO(), io.StringIO()
    code, records = asyncio.run(app.ainvoke(shlex.split(command), stdout=out, stderr=err, stdin=io.StringIO(), env={}, cwd=".", interactive=False))
    return Result(code, records, out.getvalue(), err.getvalue())


@then("the output is empty")
def the_output_is_empty(result: Result) -> None:
    assert result.out == ""


@then(parsers.parse("the output is the JSON {text}"))
def the_output_is_the_json(result: Result, text: str) -> None:
    assert [json.loads(line) for line in result.out.splitlines()] == [json.loads(text)]


@given(parsers.parse('the app "{name}" with the command "{command}", which returns a record'), target_fixture="app")
def the_app_with_a_command_that_returns_a_record(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def total() -> dict[str, int]:
        """Add up."""
        return {"amount": 10, "tax": 2, "total": 12}

    return app


@given(parsers.parse('the app "{name}" with the command "{command}", which refuses with a hint'), target_fixture="app")
def the_app_with_a_command_that_refuses_with_a_hint(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def refuse() -> str:
        """Refuse."""
        raise NarthexError("not today", hint="try tomorrow")

    return app


@given(parsers.parse('the app "{name}" with the command "{command}", which fails with a cause'), target_fixture="app")
def the_app_with_a_command_that_fails_with_a_cause(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def crash() -> str:
        """Crash."""
        try:
            raise ValueError("the cause")
        except ValueError as exc:
            raise NarthexError("the failure") from exc

    return app


@given(parsers.parse('the app "{name}" with the command "{command}", which takes a name'), target_fixture="app")
def the_app_with_a_command_that_takes_a_name(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def greet(name: str, times: int = 1) -> str:
        """Greet."""
        return " ".join([f"Hello {name}"] * times)

    return app


@given(parsers.parse('the app "{name}" with a command that cannot be declared'), target_fixture="app")
def the_app_with_a_command_that_cannot_be_declared(name: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    def needs_input(value: str) -> str:
        """A dependency that asks for an input, which a dependency cannot do."""
        return value

    @app.cmd
    def bad(value: str = Depends(needs_input)) -> str:
        """Take a dependency that is not declared the way a dependency must be."""
        return value

    return app


@when("I ask the app for its document", target_fixture="document")
def i_ask_the_app_for_its_document(app: App[Any]) -> dict[str, Any]:
    return app.document()


class Ctx(AppContext[Any]):
    """A context that cannot be made without an argument."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name


@given('the app "demo" with a context that takes an argument', target_fixture="app")
def the_app_with_a_context_that_takes_an_argument() -> App[Any]:
    return App("demo", help="A demo app.", ctx=Ctx)


@given('the app "demo" with a context that is not an AppContext', target_fixture="app")
def the_app_with_a_context_that_is_not_an_app_context() -> App[Any]:
    return App("demo", help="A demo app.", ctx=cast("type[AppContext[Any]]", object))


@then(parsers.parse('the document has the problem "{message}" at "{path}"'))
def the_document_has_the_problem(document: dict[str, Any], message: str, path: str) -> None:
    assert [(problem["message"], " ".join(problem["path"])) for problem in document["problems"]] == [(message, path)]


@given(parsers.parse('the app "{name}" with the command "{command}", which yields records'), target_fixture="app")
def the_app_with_a_command_that_yields_records(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def count() -> Iterator[int]:
        """Count to three, one record at a time."""
        yield from (1, 2, 3)

    return app


@given(
    parsers.parse('the app "{name}" with the command "{command}", which yields records and then fails'),
    target_fixture="app",
)
def the_app_with_a_command_that_yields_and_fails(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def count() -> Iterator[int]:
        """Write two records, then fail."""
        yield 1
        yield 2
        raise RuntimeError("the source went away")

    return app


@then(parsers.parse("the records are {first:d}, {second:d} and {third:d}"))
def the_records_are_three(result: Result, first: int, second: int, third: int) -> None:
    assert result.records == [first, second, third]


@then(parsers.parse("the records are {first:d} and {second:d}"))
def the_records_are_two(result: Result, first: int, second: int) -> None:
    assert result.records == [first, second]


@given('the app "demo" with a command that yields but does not say what a record is', target_fixture="app")
def the_app_with_a_command_that_yields_without_a_shape() -> App[Any]:
    app: App[Any] = App("demo", help="A demo app.")

    @app.cmd
    def bad() -> int:  # type: ignore[misc]  # pyright: ignore[reportReturnType] -- the lie is the point
        """Yield without saying what one record is."""
        yield 1  # pyright: ignore[reportReturnType] -- the annotation lies on purpose

    return app
