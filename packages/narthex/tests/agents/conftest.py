"""What the features of the agents share: the app a feature declares, and what the agent service answers."""

from __future__ import annotations

from typing import Any

from pytest_bdd import given, parsers, then, when

from narthex import Agent, App, Settings
from narthex.agents.exposure import exposed, walk
from narthex.agents.tool import tool_definition
from tests.agents.support import Model, declare


@given(parsers.parse('the app "{name}" declares:'), target_fixture="app")
def the_app_declares(name: str, datatable: list[list[str]]) -> App[Any]:
    """The app ``name``, with the commands and groups the rows of the table list."""
    app: App[Any] = App(name, help="A demo app.", agent=Agent())
    declare(app, datatable[1:])
    return app


@given(parsers.parse('the app "{name}" with settings and an agent'), target_fixture="app")
def the_app_with_settings_and_an_agent(name: str) -> App[Any]:
    return App(name, help="A demo app.", settings=Settings(Model), agent=Agent())


@given(parsers.parse('the app "{name}" with an agent named "{agent}"'), target_fixture="app")
def the_app_with_an_agent_named(name: str, agent: str) -> App[Any]:
    return App(name, help="A demo app.", agent=Agent(name=agent))


@given(parsers.parse('the app "{name}"'), target_fixture="app")
def the_app(name: str) -> App[Any]:
    """The app ``name``, which has no agent service."""
    return App(name, help="A demo app.")


@given(parsers.parse('the agent service exposes only "{names}"'))
def the_agent_service_exposes_only(app: App[Any], names: str) -> None:
    agent = app.agent
    assert agent is not None
    agent.expose = tuple(name.strip() for name in names.split(","))


@when("I ask the agent which commands it exposes", target_fixture="tools")
def i_ask_the_agent_which_commands_it_exposes(app: App[Any]) -> list[dict[str, Any]]:
    agent = app.agent
    assert agent is not None
    return [tool_definition(node) for node in walk(app.tree()) if exposed(node, agent)]


@then(parsers.parse('the tools are "{names}"'))
def the_tools_are(tools: list[dict[str, Any]], names: str) -> None:
    assert [tool["name"] for tool in tools] == [name.strip() for name in names.split(",")]


@then("no command is exposed")
def no_command_is_exposed(tools: list[dict[str, Any]]) -> None:
    assert tools == []
