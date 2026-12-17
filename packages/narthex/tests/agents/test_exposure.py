"""Which commands an agent may call: what a tool looks like, and what stops the agent surface from being declared."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from pytest_bdd import parsers, scenarios, then, when

from narthex.core.errors import StartupError

if TYPE_CHECKING:
    from narthex import App

scenarios("agents/exposure.feature")


@then(parsers.parse('the tool "{name}" is:'))
def the_tool_is(tools: list[dict[str, Any]], name: str, docstring: str) -> None:
    assert next(tool for tool in tools if tool["name"] == name) == json.loads(docstring)


@then(parsers.parse('the tool "{name}" is described as "{text}"'))
def the_tool_is_described_as(tools: list[dict[str, Any]], name: str, text: str) -> None:
    assert next(tool for tool in tools if tool["name"] == name)["description"] == text


@then(parsers.parse('the input "{field}" of the tool "{name}" is {schema}'))
def the_input_of_the_tool_is(tools: list[dict[str, Any]], field: str, name: str, schema: str) -> None:
    properties = next(tool for tool in tools if tool["name"] == name)["inputSchema"]["properties"]
    assert properties[field] == json.loads(schema)


@when("the app builds its command tree", target_fixture="refusal")
def the_app_builds_its_command_tree(app: App[Any]) -> str:
    """What the app refuses to build with, one problem per line; nothing when it builds."""
    try:
        app.tree()
    except StartupError as refusal:
        return "\n".join(refusal.errors)
    return ""


@then(parsers.parse('the app does not build: "{message}"'))
def the_app_does_not_build(refusal: str, message: str) -> None:
    assert refusal == message
