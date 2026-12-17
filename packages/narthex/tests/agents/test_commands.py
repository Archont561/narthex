"""The built-in ``agents`` commands: the agent service's own group."""

from __future__ import annotations

from typing import Any

from pytest_bdd import given, parsers, scenarios

from narthex import Agent, App, Depends, get_agent

scenarios("agents/commands.feature")


class FakeAgent(Agent):
    """An agent service with a skill document of its own."""

    def skill(self, root: App[Any]) -> str:
        return f"# {root.name} for agents"


@given(parsers.parse('the app "{name}" with an agent whose skill document is its own'), target_fixture="app")
def the_app_with_an_agent_whose_skill_document_is_its_own(name: str) -> App[Any]:
    return App(name, help="A demo app.", agent=FakeAgent())


@given(parsers.parse('the app "{name}" with the command "{command}", which asks for the agent service'), target_fixture="app")
def the_app_with_a_command_that_asks_for_the_agent_service(name: str, command: str) -> App[Any]:
    app: App[Any] = App(name, help="A demo app.")

    @app.cmd(name=command)
    def show(agent: Agent = Depends(get_agent)) -> str:
        """Name the agent service."""
        return type(agent).__name__

    return app
