"""The MCP server: what a typed MCP client is told, and what a tool call answers.

The client of these scenarios is the SDK's own: a ``mcp.ClientSession``
over a pair of memory streams, with the app's server on the other side. The
fixture ``client`` is one of those, open for the whole of a scenario and closed
after it, and its log is where the server writes what a human would read.

Run from the project root::

    pytest
"""

from __future__ import annotations

import io
import json
from typing import TYPE_CHECKING, Any

import pytest
from mcp import types
from mcp.shared.exceptions import MCPError
from pytest_bdd import given, parsers, scenarios, then, when

from tests.agents.live import Answer, LiveClient, process_tools
from tests.agents.support import demo
from tests.support import ROOT, Run, says

if TYPE_CHECKING:
    from narthex import App

scenarios("agents/mcp.feature")

PROGRAM = "from tests.agents.support import demo; demo().run(['agents', 'mcp'])"
"""What a client process runs: the server of the app that declares every command, on the process's own streams."""


@pytest.fixture
def client(app: App[Any]) -> Any:
    """A typed MCP client of the app's server, and the server with it, open for the whole scenario."""
    agent = app.agent
    assert agent is not None
    live = LiveClient(app, agent, stderr=io.StringIO(), env={}, cwd=ROOT)
    yield live
    live.close()


@when("the client starts a session", target_fixture="initialized")
def the_client_starts_a_session(client: LiveClient) -> types.InitializeResult:
    return client.initialize()


@given("the client asks for the tools", target_fixture="tools")
@when("the client asks for the tools", target_fixture="tools")
def the_client_asks_for_the_tools(client: LiveClient) -> list[types.Tool]:
    return client.tools


@when(parsers.parse('the client calls "{tool}" with {arguments}'), target_fixture="answer")
def the_client_calls(client: LiveClient, tool: str, arguments: str) -> Answer | MCPError:
    """The answer of the call, or the protocol error of a tool the server does not have."""
    try:
        return client.call_tool(tool, json.loads(arguments))
    except MCPError as exc:
        return exc


@when('the client calls "demo_files" for its progress', target_fixture="answer")
def the_client_calls_for_its_progress(client: LiveClient) -> Answer:
    return client.call_tool("demo_files", {}, progress=True)


@when("the client sends two requests at once:", target_fixture="storm")
def the_client_sends_two_requests_at_once(client: LiveClient, datatable: list[list[str]]) -> dict[str, Any]:
    """Both requests of the table on their way before either answer is waited for."""
    [tools, call] = [row[0].split(maxsplit=1) for row in datatable]
    client.start_tools()
    client.start_tool(call[0], {"name": call[1]})
    return {"client": client, "tools": tools}


@when("a client process asks the server for the tools", target_fixture="tools")
def a_client_process_asks_the_server_for_the_tools() -> list[str]:
    return process_tools(PROGRAM, ROOT)


@then(parsers.parse('the server is called "{name}"'))
def the_server_is_called(initialized: types.InitializeResult, name: str) -> None:
    assert initialized.server_info.name == name


@then(parsers.parse('the server\'s instructions are "{text}"'))
def the_servers_instructions_are(initialized: types.InitializeResult, text: str) -> None:
    assert initialized.instructions == text


@then("the client and the server agree on the protocol")
def the_client_and_the_server_agree(client: LiveClient, initialized: types.InitializeResult) -> None:
    assert client.protocol_version == initialized.protocol_version


@then(parsers.parse('the server\'s tools are "{names}"'))
def the_servers_tools_are(tools: list[types.Tool], names: str) -> None:
    assert [tool.name for tool in tools] == [name.strip() for name in names.split(",")]


@then(parsers.parse('the server\'s tools include "{name}"'))
def the_servers_tools_include(tools: list[types.Tool] | list[str], name: str) -> None:
    assert name in [tool if isinstance(tool, str) else tool.name for tool in tools]


@then(parsers.parse("the tool returns {value}"))
def the_tool_returns(answer: Answer, value: str) -> None:
    assert answer.is_error is False
    assert answer.result == json.loads(value)


@then("the tool answered with:")
def the_tool_answered_with(answer: Answer, docstring: str) -> None:
    assert answer.content == [docstring]


@then("the tool answered with the lines of text:")
def the_tool_answered_with_the_lines_of_text(answer: Answer, datatable: list[list[str]]) -> None:
    assert answer.content == [row[0] for row in datatable]


@then("the tool answers with no text")
def the_tool_answers_with_no_text(answer: Answer) -> None:
    assert answer.content == []
    assert answer.is_error is False


@then("the tool fails with:")
def the_tool_fails_with(answer: Answer, docstring: str) -> None:
    assert answer.is_error is True
    assert answer.failure == json.loads(docstring)


@then(parsers.parse('the client is refused with "{message}"'))
def the_client_is_refused(answer: Answer | MCPError, message: str) -> None:
    assert isinstance(answer, MCPError)
    assert answer.code == types.INVALID_PARAMS
    assert answer.message == message


@then(parsers.parse('the output says "{text}"'))
def the_log_says(client: LiveClient, text: str) -> None:
    assert says(client.log.getvalue(), text)


@then("the progress is:")
def the_progress_is(client: LiveClient, datatable: list[list[str]]) -> None:
    assert [(progress, total, message) for progress, total, message in client.progress] == [
        (float(progress), float(total), message) for progress, total, message in datatable
    ]


@then("the progress was reported under one token")
def the_progress_was_reported_under_one_token(client: LiveClient) -> None:
    assert [token for token, count in client.tokens.items() if count] == [next(reversed(client.tokens))]


@then(parsers.parse('the tool "{name}" returns {value}'))
def the_started_call_returns(storm: dict[str, Any], name: str, value: str) -> None:
    answer = storm["client"].wait_answer()
    assert answer.is_error is False
    assert answer.result == json.loads(value)


@then(parsers.parse('the request for the tools includes "{name}"'))
def the_started_listing_includes(storm: dict[str, Any], name: str) -> None:
    assert name in [tool.name for tool in storm["client"].wait_tools()]


def test_a_client_that_pipelines_its_requests_and_closes_is_answered(run: Run) -> None:
    """``printf ... | myapp agents mcp``: every request read is answered before the server stops.

    This is the one test of the raw wire, on purpose: the input of the server
    ends while answers are still owed, and only the server's own protocol has a
    say in whether they are written. A typed client never closes before it has
    what it asked for, so it cannot show this.
    """
    ask: dict[str, Any] = {"protocolVersion": types.LATEST_PROTOCOL_VERSION, "capabilities": {}}
    ask["clientInfo"] = {"name": "test", "version": "0"}
    messages: list[dict[str, Any]] = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": ask},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "demo_greet", "arguments": {"name": "Ada"}}},
    ]
    sent = "".join(json.dumps(message) + "\n" for message in messages)
    code, _, out, err = run(demo(), "agents", "mcp", stdin=sent)
    answers: list[dict[str, Any]] = [json.loads(line) for line in out.splitlines()]
    called = next(answer for answer in answers if answer["id"] == 3)
    assert code == 0, err
    assert {answer["id"] for answer in answers} == {1, 2, 3}
    assert called["result"]["structuredContent"] == {"result": "Hello Ada"}
