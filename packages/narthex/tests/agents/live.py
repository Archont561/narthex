"""A typed MCP client, open for as long as one test needs it, and the server it speaks to.

The tests of the server speak through the SDK's own client: a
``mcp.ClientSession`` opened over a pair of memory streams, with the app's
server on the other side. The client owns the handshake, turns every answer into
a typed result, and delivers the progress of a tool call where the call asked
for it, so a test asserts on objects rather than on JSON-RPC documents.

A session is an async context manager around a task group: it cannot be opened
in one call and used in the next. ``LiveClient`` therefore runs one task on
a loop of its own for the session's whole life, and sends it every call. The
server runs beside it in the same loop, from the same pair of streams, so a
call and its answer travel the way they do for any client of the protocol.

A subprocess serves the same app for the tests of a server on the streams of a
process: there the client is the SDK's ``mcp.client.stdio.stdio_client``.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import os
import sys
import threading
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import anyio
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_client_server_memory_streams

from narthex.agents.mcp import McpServer

if TYPE_CHECKING:
    import io
    from pathlib import Path

    from narthex import App
    from narthex.agents.ports import AgentPort

SECONDS = 30.0
"""How long a call waits for its answer, and how long a client waits for its server to stop."""


@dataclass
class Answer:
    """What one tool call was answered: whether the server called it a failure, and what it carried."""

    is_error: bool
    """True when the server answered the call as a failure of the tool."""

    structured: Any
    """``structuredContent`` of the answer: the record the command returned, or the body of its failure."""

    content: list[str] = field(default_factory=list[str])
    """The blocks of text of the answer, as the command wrote them."""

    @property
    def result(self) -> Any:
        """The record the tool returned."""
        return self.structured["result"]

    @property
    def failure(self) -> dict[str, Any]:
        """The body of the failure: its kind, its code, its message and its exit code."""
        body: dict[str, Any] = self.structured["error"]
        return body

    def __str__(self) -> str:
        """The answer as the text it carried, when a test asserts the whole of it."""
        return "\n".join(self.content)


class LiveClient:
    """A typed MCP client of ``app``, and the server it speaks to, open until the test closes it."""

    def __init__(self, app: App[Any], agent: AgentPort, *, stderr: io.StringIO, env: dict[str, str], cwd: Path) -> None:
        self.server = McpServer(app, agent, stderr=stderr, env=env, cwd=cwd)
        self.app = app
        self.log = stderr
        """The log of the server: what its commands write for a human."""
        self.progress: list[tuple[float, float | None, str | None]] = []
        """The progress reports the client was sent, in the order they arrived."""
        self.tokens: Counter[str] = Counter()
        """How many reports each progress token was sent."""
        self.session: ClientSession | None = None
        """The session the calls are made on, once it is open."""
        self.result: types.InitializeResult | None = None
        """What the server said of itself when the session was opened, once it has."""
        self.error: BaseException | None = None
        """What the server failed with, if anything."""
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._future: Any = None
        self._stop: asyncio.Event | None = None
        self._started = threading.Event()
        self._token: str | None = None
        self._sent: list[concurrent.futures.Future[Any]] = []
        self._tools: concurrent.futures.Future[types.ListToolsResult] | None = None
        self._answer: concurrent.futures.Future[Answer] | None = None
        self._thread.start()
        self._future = asyncio.run_coroutine_threadsafe(self._serve(), self._loop)
        if not self._started.wait(SECONDS):
            raise RuntimeError("the MCP client did not start")

    @property
    def tools(self) -> list[types.Tool]:
        """The tools the server offers, as the client listed them."""
        listing: types.ListToolsResult = self._wait(self._open().list_tools())
        return listing.tools

    def initialize(self) -> types.InitializeResult:
        """What the server said of itself when the session was opened."""
        return self._initialized()

    @property
    def protocol_version(self) -> str:
        """The protocol version the client and the server agreed on."""
        version = self._open().protocol_version
        assert version is not None
        return version

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None, *, progress: bool = False) -> Answer:
        """Call a tool: its answer, or the protocol error of a tool that does not exist.

        ``progress`` asks the server for the progress of the call, as a client
        does when it will show it; what arrives is in ``progress``.
        """
        token = f"token-{len(self.tokens) + 1}"
        callback = self._on_progress if progress else None
        meta = types.RequestParamsMeta({"progress_token": token}) if progress else None
        if progress:
            self.tokens[token] = 0
            self._token = token
        answer = self._wait(self._open().call_tool(name, arguments or {}, progress_callback=callback, meta=meta))
        self._token = None
        if isinstance(answer, types.InputRequiredResult):
            raise RuntimeError("a narthex tool never asks the client for more input")
        return Answer(
            is_error=answer.is_error,
            structured=answer.structured_content,
            content=[block.text for block in answer.content if isinstance(block, types.TextContent)],
        )

    def start_tool(self, name: str, arguments: dict[str, Any] | None = None) -> concurrent.futures.Future[Answer]:
        """Send a tool call without waiting for its answer: one of the calls of a client that does not wait."""
        session = self._open()
        future: concurrent.futures.Future[Answer] = concurrent.futures.Future()
        sent = asyncio.run_coroutine_threadsafe(session.call_tool(name, arguments or {}), self._loop)

        def settle(completed: concurrent.futures.Future[Any]) -> None:
            error = completed.exception()
            if error is not None:
                future.set_exception(error)
                return
            answered = completed.result()
            future.set_result(
                Answer(
                    is_error=answered.is_error,
                    structured=answered.structured_content,
                    content=[block.text for block in answered.content if isinstance(block, types.TextContent)],
                )
            )

        sent.add_done_callback(settle)
        self._sent.append(sent)
        self._answer = future
        return future

    def wait(self) -> None:
        """Wait for every call the test sent without waiting, and raise what one of them failed with."""
        for sent in self._sent:
            sent.result(timeout=SECONDS)
        self._sent.clear()

    def wait_tools(self) -> list[types.Tool]:
        """Wait for the listing the test asked for without waiting, and give back the tools."""
        assert self._tools is not None, "the client did not ask for its tools without waiting"
        listing: types.ListToolsResult = self._tools.result(timeout=SECONDS)
        self._tools = None
        return listing.tools

    def wait_answer(self) -> Answer:
        """Wait for the call the test sent without waiting, and give back its answer."""
        assert self._answer is not None, "the client did not send a call without waiting"
        answer = self._answer.result(timeout=SECONDS)
        self._answer = None
        return answer

    def start_tools(self) -> concurrent.futures.Future[types.ListToolsResult]:
        """Ask for the tools without waiting for them: the request of a client that does not wait."""
        future: concurrent.futures.Future[types.ListToolsResult] = concurrent.futures.Future()
        sent = asyncio.run_coroutine_threadsafe(self._open().list_tools(), self._loop)

        def settle(completed: concurrent.futures.Future[Any]) -> None:
            error = completed.exception()
            if error is not None:
                future.set_exception(error)
                return
            future.set_result(completed.result())

        sent.add_done_callback(settle)
        self._sent.append(sent)
        self._tools = future
        return future

    def close(self) -> None:
        """Close the session and stop the server: what every test does at its end, whatever it asserted."""
        for sent in self._sent:
            with contextlib.suppress(Exception):
                sent.result(timeout=SECONDS)
        self._sent.clear()
        self._end()
        with contextlib.suppress(Exception):
            self._future.result(timeout=SECONDS)
        if not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=SECONDS)
        if not self._loop.is_closed():
            self._loop.close()

    def _end(self) -> None:
        """Tell the session task to stop, from whichever thread the test is on."""
        if self._stop is not None and not self._stop.is_set():
            self._loop.call_soon_threadsafe(self._stop.set)

    def _open(self) -> ClientSession:
        if self.error is not None:
            raise self.error
        session = self.session
        if session is None:
            raise RuntimeError("the MCP client is not open")
        return session

    def _initialized(self) -> types.InitializeResult:
        self._open()
        result = self.result
        if result is None:
            raise RuntimeError("the MCP client is not initialized")
        return result

    async def _serve(self) -> None:
        """Open the session and hold it, and the server with it, until the test closes this client."""
        manager = create_client_server_memory_streams()
        try:
            client_streams, server_streams = await manager.__aenter__()
            client_read, client_write = client_streams
            server_read, server_write = server_streams
            group = anyio.create_task_group()
            async with group:
                server = self.server.server
                group.start_soon(server.run, server_read, server_write, server.create_initialization_options())
                async with ClientSession(client_read, client_write) as session:
                    self.result = await session.initialize()
                    self.session = session
                    self._stop = asyncio.Event()
                    self._started.set()
                    await self._stop.wait()
                group.cancel_scope.cancel()
        except BaseException as exc:  # a server that fails is the test's to see
            self.error = exc
            self._started.set()
        finally:
            with contextlib.suppress(Exception):
                await manager.__aexit__(None, None, None)

    async def _on_progress(self, progress: float, total: float | None, message: str | None) -> None:
        self.progress.append((progress, total, message))
        if self._token is not None:
            self.tokens[self._token] += 1

    def _wait(self, coro: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout=SECONDS)


def process_tools(program: str, root: Path) -> list[str]:
    """The tools a subprocess serves on its own streams, asked for by the SDK's client, with the session's protocol version.

    The client closes its side once it has the listing, as ``printf ... | myapp
    agents mcp`` closes its pipe, and the server answers what it was sent and
    exits cleanly.
    """
    answer = asyncio.run(_process_session(program, root))
    return answer


async def _process_session(program: str, root: Path) -> list[str]:
    """One session of the SDK's stdio client with a server in a process of its own."""
    parameters = StdioServerParameters(command=sys.executable, args=["-c", program], cwd=root, env={**os.environ, "PYTHONPATH": str(root / "src")})
    async with stdio_client(parameters) as streams:
        read, write = streams
        async with ClientSession(read, write) as session:
            await session.initialize()
            return [tool.name for tool in (await session.list_tools()).tools]
