"""The transport the MCP server speaks over: the SDK's stdio streams, and what must be answered before they close.

The low-level server of the SDK stops, cancelling what it is doing, the moment its input
ends. A client that pipelines its requests and closes its side at once, as
``printf ... | myapp agents mcp`` does, would lose the answers to the requests the server
had already read: ``Draining`` holds the end back until every request read has been
answered, or ``DRAIN_SECONDS`` have passed.

None of this knows what a tool is. ``McpServer`` composes it.
"""

from __future__ import annotations

import contextlib
import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, Self, TextIO

import anyio

try:
    from mcp import types
    from mcp.server.stdio import stdio_server
    from mcp.shared.message import SessionMessage
except ImportError as _absent:  # the one failure a user can fix by installing something
    from ..extras import missing

    raise missing("mcp") from _absent

if TYPE_CHECKING:
    import contextvars
    from collections.abc import AsyncGenerator
    from types import TracebackType

    from mcp.shared._stream_protocols import ReadStream, WriteStream

DRAIN_SECONDS = 5.0
"""How long the transport waits, once its input has ended, for the answers it still owes."""


@asynccontextmanager
async def stdio(stdin: TextIO, stdout: TextIO, *, log: TextIO) -> AsyncGenerator[tuple[Any, Any], None]:
    """The SDK's stdio transport on two text streams.

    The process's own stdin and stdout are handed to the SDK as they are: while
    it serves, fd 0 points at the null device and fd 1 at stderr, so a stray
    write to a descriptor cannot corrupt the protocol. A buffered ``print``
    would still reach the real stdout when the interpreter flushes it at exit,
    after the SDK has given the descriptor back, so ``sys.stdout`` is the log
    for as long as the server runs. Any other streams, such as the buffers of an
    in-process ``invoke``, are wrapped as they are.
    """
    if stdin is sys.stdin and stdout is sys.stdout:
        async with stdio_server() as streams:  # the SDK claims fd 1 from sys.stdout as it is now
            with contextlib.redirect_stdout(log):
                yield streams
    else:
        async with stdio_server(anyio.wrap_file(stdin), anyio.wrap_file(stdout)) as streams:
            yield streams


class Owed:
    """The requests read from the client that have not been answered yet."""

    def __init__(self) -> None:
        self.ids: set[int | str] = set()
        self.ended = False
        self.settled = anyio.Event()

    def read(self, message: SessionMessage | Exception) -> None:
        """Note what one message from the client asks for."""
        body = message.message if isinstance(message, SessionMessage) else None
        if isinstance(body, types.JSONRPCRequest):
            self.ids.add(body.id)
        elif isinstance(body, types.JSONRPCNotification) and body.method == "notifications/cancelled":
            request_id = (body.params or {}).get("requestId")
            if isinstance(request_id, (int, str)):
                self.ids.discard(request_id)  # a request the client gave up on is never answered

    def answered(self, message: SessionMessage) -> None:
        """Note that one message to the client answers a request."""
        body = message.message
        if isinstance(body, (types.JSONRPCResponse, types.JSONRPCError)) and body.id is not None:
            self.ids.discard(body.id)
        if self.ended and not self.ids:
            self.settled.set()


class Draining:
    """The read side the SDK sees: the transport's messages, and at its end the answers still owed.

    The SDK stops the server, cancelling what it is doing, the moment its input
    ends. A client that pipelines its requests and closes its side at once, as
    ``printf ... | myapp agents mcp`` does, would lose the answers to the
    requests the server had already read; here the end is held back until every
    request read has been answered, or ``DRAIN_SECONDS`` have passed.
    """

    def __init__(self, inner: ReadStream[SessionMessage | Exception], owed: Owed) -> None:
        self._inner = inner
        self._owed = owed
        self.last_context: contextvars.Context | None = None

    async def receive(self) -> SessionMessage | Exception:
        """One message from the client; at the end of the input, held back until every request read is answered."""
        try:
            message = await self._inner.receive()
        except anyio.EndOfStream:
            self._owed.ended = True
            if self._owed.ids:
                with anyio.move_on_after(DRAIN_SECONDS):
                    await self._owed.settled.wait()
            raise
        self.last_context = getattr(self._inner, "last_context", None)
        self._owed.read(message)
        return message

    async def aclose(self) -> None:
        """Close the read side below."""
        await self._inner.aclose()

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> SessionMessage | Exception:
        try:
            return await self.receive()
        except anyio.EndOfStream:
            raise StopAsyncIteration from None

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None) -> bool | None:
        await self.aclose()
        return None


class Answering:
    """The write side the SDK sees: the transport's messages, and a note of what each answer settles."""

    def __init__(self, inner: WriteStream[SessionMessage], owed: Owed) -> None:
        self._inner = inner
        self._owed = owed

    async def send(self, message: SessionMessage) -> None:
        """Write one message to the client, and note the request it answers as settled."""
        await self._inner.send(message)
        self._owed.answered(message)

    async def aclose(self) -> None:
        """Close the write side below."""
        await self._inner.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None) -> bool | None:
        await self.aclose()
        return None
