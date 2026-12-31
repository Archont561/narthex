"""The MCP server: the exposed commands as tools, served with the MCP Python SDK.

``<app> agents mcp`` speaks MCP over stdio. The low-level
``mcp.server.Server`` of the SDK owns the protocol and answers the
handshake, ``tools/list`` and ``tools/call``. A tool call runs the same engine
as the CLI with an ``McpHost``: records become the tool result, console
lines go to the server's stderr, a missing input is a tool error, and progress
is reported to the client when it asked for it.
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import io
import time
from typing import TYPE_CHECKING, Any, TextIO

try:
    from mcp import types
    from mcp.server import Server
    from mcp.shared.exceptions import MCPError
except ImportError as _absent:  # the one failure a user can fix by installing something
    from ..extras import missing

    raise missing("mcp") from _absent

from ..core.codecs import codec
from ..core.conversion import convert_json
from ..core.declarations.field import UNSET
from ..core.errors import Refused, UsageError, failure_body, first_leaf
from ..output.json import json_line
from ..runtime.models import Options, ProgressEvent, PromptSpec
from ..runtime.native import NativeResult, drive_bound
from .exposure import exposed, walk
from .tool import tool_definition
from .transport import Answering, Draining, Owed, stdio

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from mcp.server.context import ServerRequestContext
    from mcp.server.session import ServerSession

    from ..app import App
    from ..core.declarations.command import Command
    from ..core.tree import Node
    from .ports import AgentPort

NOTIFY_SECONDS = 0.1
"""How often a progress line is reported to the client: one notification per interval, not per event."""


class McpHost:
    """The host of one tool call: no terminal, no stdout, the client reachable only through its session.

    A tool call runs on the server's event loop, so a handler that blocks holds
    the server up until it returns. When the client cancels the call the SDK
    cancels this task: ``ctx.cancelled`` turns true and the next ``await``
    raises.
    """

    def __init__(self, session: ServerSession, *, stderr: TextIO) -> None:
        self._session = session
        self._stderr = stderr
        self._task = asyncio.current_task()
        self._label = ""
        self._total: float | None = None
        self._count = 0
        self._seq = -1.0
        self._last = 0.0
        self._pending: asyncio.Task[None] | None = None

    @property
    def stdout(self) -> TextIO | None:
        """No stream for records: an MCP client reads them from the result of the tool call."""
        return None

    @property
    def stderr(self) -> TextIO:
        """The log of the server: where the framework writes what the client cannot see."""
        return self._stderr

    @property
    def stdin(self) -> TextIO:
        """An empty stream: a tool call has no terminal to read a question from."""
        return io.StringIO("")

    @property
    def interactive(self) -> bool:
        """False: there is no terminal to ask, so every value must arrive as a tool argument."""
        return False

    @property
    def cancelled(self) -> bool:
        """True when the client cancelled the tool call this command answers."""
        return self._task is not None and self._task.cancelling() > 0

    @property
    def width(self) -> int:
        """The width to lay text out for: 80 columns, for a client that has no terminal."""
        return 80

    @property
    def color(self) -> bool:
        """False: no ANSI styles, whatever the client is."""
        return False

    @property
    def tty(self) -> bool:
        """False: a tool call's result is read by a client's parser, not by a person at a terminal.

        What it means here is that there is no terminal to lay text out *for*:
        the result is a value the protocol carries, so a table drawn as a box
        would be a picture of a table inside a JSON string.
        """
        return False

    @property
    def unicode(self) -> bool:
        """True: box-drawing characters, which an MCP client takes as UTF-8."""
        return True

    def configure(self, *, no_input: bool, no_color: bool) -> None:
        """The root switches change nothing here: a tool call is never prompted and never styled."""
        return None

    def ask(self, spec: PromptSpec) -> Any:
        """The answer to ``spec``: its default, else a usage error that asks for a tool argument."""
        if spec.default is not UNSET:
            return spec.default
        raise UsageError(f"missing {spec.what}; pass it as a tool argument")

    def confirm(self, message: str, *, default: bool = False) -> bool:
        """A confirmation cannot be asked for, so it is refused."""
        raise Refused(f"confirmation is required and this client cannot ask: {message}")

    def write(self, text: str) -> None:
        """Write ``text`` to the log, at once."""
        self._stderr.write(text)
        self._stderr.flush()

    def progress(self, event: ProgressEvent) -> None:
        """Report ``event`` to the client as a progress notification, now and then."""
        match event.kind:
            case "start":
                self._label = event.text or ""
                self._total = event.total
                self._count = 0
            case "advance":
                self._count += event.amount
            case "label":
                self._label = event.text or self._label
            case "stop":
                self._total = None
                return
        progress = float(self._count)
        if progress <= self._seq:
            return  # nothing new since the last report
        now = time.monotonic()
        if now - self._last < NOTIFY_SECONDS:
            return
        self._last = now
        self._seq = progress
        previous, self._pending = self._pending, None
        self._pending = asyncio.create_task(self._report(previous, progress, self._total, self._label))

    async def _report(self, previous: asyncio.Task[None] | None, progress: float, total: float | None, message: str) -> None:
        """Send one progress notification, after the one before it."""
        if previous is not None:
            await asyncio.wait([previous])
        try:
            await self._session.report_progress(progress, total=total, message=message)
        except Exception as exc:  # a client that cannot take the report must not fail the command
            self._stderr.write(f"mcp: cannot report progress: {exc}\n")

    async def close(self) -> None:
        """Wait for the progress reports still on their way."""
        pending, self._pending = self._pending, None
        if pending is not None:
            await asyncio.wait([pending])

    def flush(self, *, force: bool = False) -> None:
        """Nothing is buffered here: every line goes out as it is written."""
        return None

    def finish(self) -> None:
        """Nothing to leave clean: the log is written as it is made."""
        return None


def _version(name: str) -> str:
    """The version of the distribution that named the app, or ``0.0.0`` when it is not installed."""
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "0.0.0"


class McpServer:
    """The exposed commands of one app as MCP tools.

    The SDK's low-level ``mcp.server.Server`` owns the protocol; this class
    answers its two tool methods and turns each call into one engine run.
    """

    def __init__(self, root: App[Any], agent: AgentPort, *, stderr: TextIO, env: Mapping[str, str], cwd: Path) -> None:
        self._root = root
        self._agent = agent
        self._stderr = stderr
        self._env = env
        self._cwd = cwd
        self._tools: dict[str, tuple[Node, Command]] = {}
        self._definitions: list[types.Tool] = []
        for node in walk(root.tree()):
            command = node.command
            if command is None or not exposed(node, agent):
                continue
            definition = tool_definition(node)
            self._tools[definition["name"]] = (node, command)
            self._definitions.append(
                types.Tool(
                    name=definition["name"],
                    description=definition["description"],
                    input_schema=definition["inputSchema"],
                )
            )
        self.server: Server[Any] = Server(
            agent.name or root.name,
            version=_version(root.name),
            instructions=root.help or None,
            on_list_tools=self.list_tools,
            on_call_tool=self.call_tool,
        )

    async def serve(self, *, stdin: TextIO, stdout: TextIO) -> None:
        """Serve MCP over ``stdin`` and ``stdout`` until the input ends and every request read has been answered."""
        async with stdio(stdin, stdout, log=self._stderr) as streams:
            read, write = streams
            owed = Owed()
            await self.server.run(Draining(read, owed), Answering(write, owed), self.server.create_initialization_options())

    def tools(self) -> list[types.Tool]:
        """The tools this server offers: one for each exposed command, in the order they were declared."""
        return list(self._definitions)

    async def list_tools(self, ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None) -> types.ListToolsResult:
        """What ``tools/list`` answers: every tool this server offers."""
        return types.ListToolsResult(tools=self.tools())

    async def call_tool(self, ctx: ServerRequestContext[Any], params: types.CallToolRequestParams) -> types.CallToolResult:
        """What ``tools/call`` answers: one engine run of the command the tool names."""
        entry = self._tools.get(params.name)
        if entry is None:
            raise MCPError(types.INVALID_PARAMS, f"unknown tool {params.name!r}")
        node, command = entry
        arguments = params.arguments or {}
        known = {param.name for param in command.inputs} | {"dry_run"}
        unknown = sorted(set(arguments) - known)
        if unknown:
            return self._failure(
                UsageError(
                    f"unknown argument {unknown[0]!r} for {params.name}",
                    hint="known arguments: " + ", ".join(sorted(known)),
                )
            )
        try:
            given = {
                param.name: convert_json(param.type, arguments[param.name], what=param.name, converter=param.convert)
                for param in command.inputs
                if param.name in arguments
            }
            dry_run = convert_json(bool, arguments.get("dry_run", False), what="dry_run")
        except UsageError as exc:
            return self._failure(exc)
        options = Options(json=True, dry_run=dry_run, no_input=True, no_color=True)
        host = McpHost(ctx.session, stderr=self._stderr)
        result = await drive_bound(
            self._root,
            node,
            given,
            options,
            host=host,
            env=self._env,
            cwd=self._cwd,
            # MCP returns the structured error itself; do not also print a CLI
            # failure report to the server log.
            report_failures=False,
        )
        error = result.error
        if error is not None and isinstance(first_leaf(error), asyncio.CancelledError):
            raise error  # the client gave up on this call: let the cancellation run its course
        await host.close()
        return self._result(result)

    def _result(self, result: NativeResult) -> types.CallToolResult:
        if result.error is not None and not isinstance(first_leaf(result.error), SystemExit):
            return self._failure(result.error)
        if not result.records:
            return types.CallToolResult(content=[])
        value = result.records[0] if len(result.records) == 1 else result.records
        return types.CallToolResult(
            content=[types.TextContent(text=json_line(record)) for record in result.records],
            structured_content={"result": codec.json_of(value)},
            is_error=False,
        )

    def _failure(self, error: BaseException) -> types.CallToolResult:
        body = failure_body(error)
        return types.CallToolResult(
            content=[types.TextContent(text=str(body["message"]))],
            structured_content={"error": body},
            is_error=True,
        )
