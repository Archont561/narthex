"""The Python Host over the Rust core (decision-28, doc-31 §3).

This module is the other half of the PyO3 seam. Python reflects the app into
the IR and hands the whole invocation to `narthex_native.run`; the Rust
`narthex-core` pipeline tokenizes, binds, validates, resolves the dependency
graph, runs the hooks, renders and reports. Python-shaped bodies cross back
through three methods on the host object below:

* ``call(module, qualname, args_json, cx)`` -- a handler, hook or renderer body
* ``provide(module, qualname, phase, args_json, cx)`` -- a dependency body, in
  its signature (``plan``) and run (``run``) phases
* ``ask(question_json, cx)`` -- a prompt, drawn by the Python host

``default_factory(path, param_name)`` is declaration metadata, not another
body crossing: it names a private provider for the Rust resolver without
calling the factory or introducing a Python-engine fallback.

The reflection stays here: the declarations the IR was written from are
walked once into a registry keyed by ``module:qualname``, so a body is called
with the signature and the slots Python reflected, never with a Rust re-read
of CPython's typing. ``ctx`` and ``plan`` are the real Python objects of the
invocation; the core's plan is shared with them so a dry run's steps are
written once, by Rust.

Values cross as JSON. A value Python can write as JSON crosses as itself; a
value with a Python text or JSON form crosses in the form the run's mode
needs, and the original object is kept beside its encoding so the records and
the arguments a body receives are the objects Python produced, not
transcriptions of them. A Python exception is translated at the boundary into
the failure the taxonomy already defines and raised as :class:`CrossingFailure`,
which the binding reads into its own ``Failure``.

Nothing here is a second engine, and since task-71 there is no second engine to
be: the public ``App``, ``narthex.testing`` and console paths call
:func:`run_native` directly, the pure-Python pipeline and its argument parser are
deleted, and the parity harness compares this binding against the Rust binary
rather than against an oracle.
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import json
import math
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any, TypeVar, cast

from ..core.codecs import codec
from ..core.conversion import converter, validate
from ..core.declarations.base import plain
from ..core.declarations.command import call_arguments
from ..core.declarations.command_hook import Outcome
from ..core.declarations.depends import Depends
from ..core.declarations.field import UNSET
from ..core.errors import (
    Conflict,
    NarthexError,
    NotFound,
    Refused,
    StartupError,
    UsageError,
    failure_body,
    first_leaf,
)
from ..core.origin import Origin, Source
from ..core.reflect import hints_of, is_context, is_plan, item_type
from ..core.secret import Secret, redacted
from ..output.shapes import as_mapping
from .invocation import new_invocation, prompt_spec, template_dirs
from .models import Options, PromptSpec

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.declarations.command import Command, Input
    from ..core.tree import Node
    from .ports import Host

__all__ = ["CrossingFailure", "NativeResult", "drive_bound", "run_bound_native", "run_native"]

T = TypeVar("T")


# ------------------------------------------------------------------ failures


class CrossingFailure(Exception):
    """A Python exception translated into the failure the run must report.

    The binding looks for ``__narthex_failure__`` on an exception it catches
    and rebuilds its ``Failure`` from that mapping; anything else becomes a
    foreign internal failure labeled with the exception's type.
    """

    def __init__(self, failure: dict[str, Any]) -> None:
        super().__init__(failure.get("message", ""))
        self.failure = failure
        self.__narthex_failure__ = failure


def _canonical(value: Any) -> str:
    """One text for one JSON value, independent of key order."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _transport_qualname(fn: Callable[..., Any]) -> str:
    """The private identity of one Python body in the native transport.

    Two closures can have the same module, qualname and source location. The
    public IR intentionally uses the readable qualname; the transport adds an
    identity suffix so the Rust graph does not confuse those closures. The
    suffix is removed by the host's registry lookup, never shown to an app.
    """
    return f"{getattr(fn, '__qualname__', '')}#narthex:{id(fn):x}"


def _transport_key(fn: Callable[..., Any]) -> tuple[str, str]:
    return (getattr(fn, "__module__", ""), _transport_qualname(fn))


def _is_json_native(value: Any) -> bool:
    """True when JSON has the value without a codec: scalars and containers of them."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return True
    if isinstance(value, (list, tuple)):
        return all(_is_json_native(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _is_json_native(item) for key, item in value.items())
    return False


# --------------------------------------------------------------------- loop


async def _await(awaitable: Any) -> Any:
    """Await one awaitable, or answer a plain value with itself."""
    if inspect.isawaitable(awaitable):
        return await awaitable
    return awaitable


_ACTIVE_INVOCATION: ContextVar[Any] = ContextVar("narthex_native_invocation", default=None)


_TASK_FACTORY_ATTR = "_narthex_native_task_factory_state"


class _TaskFactoryState:
    """One task factory per loop, shared by concurrent native invocations."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.previous = loop.get_task_factory()
        self.trackers: list[_Loop] = []
        loop.set_task_factory(self._factory)

    def _factory(self, loop: asyncio.AbstractEventLoop, coro: Any, **kwargs: Any) -> asyncio.Future[Any]:
        previous = self.previous
        task = asyncio.Task(coro, loop=loop, **kwargs) if previous is None else previous(loop, coro, **kwargs)
        context = kwargs.get("context")
        marker = context.get(_ACTIVE_INVOCATION) if context is not None else _ACTIVE_INVOCATION.get()
        if marker is not None:
            for tracker in tuple(self.trackers):
                if marker is tracker:
                    tracker._owned.add(task)
                    break
        return task

    def remove(self, tracker: _Loop) -> None:
        if tracker in self.trackers:
            self.trackers.remove(tracker)
        if self.trackers:
            return
        if self.loop.get_task_factory() == self._factory:
            self.loop.set_task_factory(self.previous)
        if getattr(self.loop, _TASK_FACTORY_ATTR, None) is self:
            delattr(self.loop, _TASK_FACTORY_ATTR)


class _Loop:
    """Track and drain the Python loop belonging to one native invocation.

    The loop is created by the public entry when necessary and is passed to
    Rust, so there is never a second loop on a Tokio worker. A shared scoped
    task factory records tasks created while a Host body has the invocation
    marker in its context. Cleanup can therefore cancel only those tasks on a
    caller-owned loop; an owned loop can drain everything before closing.
    """

    def __init__(
        self,
        event_loop: asyncio.AbstractEventLoop | None = None,
        *,
        owned: bool = False,
        previous_event_loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self._event_loop = event_loop
        self._loop = event_loop
        self._owned_loop = owned
        self._previous_event_loop = previous_event_loop
        self._owned: set[asyncio.Future[Any]] = set()
        self._state: _TaskFactoryState | None = None
        if event_loop is not None:
            state = getattr(event_loop, _TASK_FACTORY_ATTR, None)
            if not isinstance(state, _TaskFactoryState):
                state = _TaskFactoryState(event_loop)
                setattr(event_loop, _TASK_FACTORY_ATTR, state)
            state.trackers.append(self)
            self._state = state

    def mark(self) -> Any:
        """Mark tasks created by the current Host body as belonging to this run."""
        return _ACTIVE_INVOCATION.set(self)

    def unmark(self, token: Any) -> None:
        _ACTIVE_INVOCATION.reset(token)

    def _tasks(self, *, everything: bool = False) -> list[asyncio.Future[Any]]:
        loop = self._loop
        if loop is None or loop.is_closed():
            return []
        tasks = asyncio.all_tasks(loop)
        if everything:
            return list(tasks)
        return [task for task in tasks if task in self._owned]

    @staticmethod
    def _consume(task: asyncio.Future[Any]) -> None:
        """Retrieve a finished task's exception during invocation cleanup."""
        if not task.done() or task.cancelled():
            return
        with suppress(BaseException):
            task.exception()

    async def _drain(self, *, everything: bool = False) -> None:
        """Cancel and gather until no invocation task remains."""
        while True:
            pending = self._tasks(everything=everything)
            if not pending:
                break
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        for task in self._owned:
            self._consume(task)
        self._owned.clear()

    async def _drain_external(self) -> None:
        await self._drain()

    def _drain_sync(self) -> None:
        """Drain a loop that is not running, without blocking a running loop."""
        loop = self._loop
        if loop is None or loop.is_closed() or loop.is_running():
            return
        while True:
            pending = self._tasks(everything=self._owned_loop)
            if not pending:
                break
            for task in pending:
                task.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        for task in self._owned:
            self._consume(task)
        self._owned.clear()

    def _restore_factory(self) -> None:
        state = self._state
        self._state = None
        if state is not None:
            state.remove(self)

    async def _finish_external(self) -> None:
        try:
            await self._drain_external()
        finally:
            self._restore_factory()

    def close(self) -> None:
        """Drain this invocation and close only a loop owned by the entry."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        if loop.is_running():
            try:
                current = asyncio.get_running_loop()
            except RuntimeError:
                current = None
            if current is loop:
                raise RuntimeError("an invocation's running loop must be drained with aclose")
            future = asyncio.run_coroutine_threadsafe(self._finish_external(), loop)
            future.result()
            return
        try:
            self._drain_sync()
            if self._owned_loop:
                loop.run_until_complete(loop.shutdown_asyncgens())
                if hasattr(loop, "shutdown_default_executor"):
                    loop.run_until_complete(loop.shutdown_default_executor())
        finally:
            self._restore_factory()
            if self._owned_loop:
                try:
                    loop.close()
                finally:
                    self._loop = None
                    if self._event_loop is loop:
                        self._event_loop = None
                        previous = self._previous_event_loop
                        asyncio.set_event_loop(previous if previous is not None and not previous.is_closed() else None)

    async def aclose(self) -> None:
        """Drain without blocking or closing the caller's running loop."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        if loop.is_running():
            try:
                current = asyncio.get_running_loop()
            except RuntimeError:
                current = None
            if current is loop:
                await self._finish_external()
                return
            future = asyncio.run_coroutine_threadsafe(self._finish_external(), loop)
            await asyncio.wrap_future(future)
            return
        self.close()


# -------------------------------------------------------------------- plan


class _PlanForwarder:
    """Forward the invocation's real ``Plan`` steps into the core's shared plan.

    The invocation keeps Python's ``Plan`` exactly as the engine has it; its
    own ``emit_plan`` is suppressed because Rust writes the dry-run record.
    After each crossing, the steps declared since the last one are recorded
    into the core's plan, which is what the pipeline writes when the handler
    ends.
    """

    def __init__(self, invocation: Any, shared: Any) -> None:
        self._invocation = invocation
        self._shared = shared
        self._sent = 0

    def sync(self) -> None:
        """Record every step declared since the last sync."""
        steps = self._invocation.plan.steps
        for step in steps[self._sent :]:
            self._shared.record(step)
        self._sent = len(steps)


# ------------------------------------------------------------------ adapter


@dataclass
class NativeResult:
    """What one native run produced, beside the streams it wrote.

    ``stdout`` and ``stderr`` are the bytes the core wrote; Python-side writes
    went to the host's own streams as they happened, so a caller comparing
    whole streams reads them from the host.
    """

    exit_code: int
    records: list[Any]
    stdout: str
    stderr: str
    error: BaseException | None = None


class HostAdapter:
    """The Python object ``narthex_native.PyHost`` drives: the Host SPI's bodies.

    One adapter belongs to one run. It holds the app's declarations, the
    invocation's real context and plan, the values each provider produced,
    and the original objects beside their encodings.
    """

    def __init__(
        self,
        app: App[Any],
        *,
        host: Host,
        env: Mapping[str, str],
        cwd: Path,
        argv: Sequence[str],
        event_loop: asyncio.AbstractEventLoop | None = None,
        loop_owned: bool = False,
        previous_event_loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self.app = app
        self.terminal = host
        self.env = env
        self.cwd = cwd
        self.argv = tuple(argv)
        self._loop = _Loop(event_loop, owned=loop_owned, previous_event_loop=previous_event_loop)
        self._inv: Any = None
        self._forwarder: _PlanForwarder | None = None
        self._json_mode = False
        self._declarations: dict[tuple[str, str], Any] = {}
        self._providers: dict[str, Callable[..., Any]] = {}
        self._factory_params: dict[str, Input] = {}
        self._nodes: dict[tuple[str, ...], Node] = {}
        self._provided: dict[str, Any] = {}
        self._prompt_answers: dict[str, Any] = {}
        self._registry: dict[str, Any] = {}
        # A provider value gets its own token. The core carries that token as
        # an opaque JSON value, so a cached value and a fresh value never get
        # confused by having the same text or JSON encoding.
        self._provider_serial = 0
        # The original of a handler result, keyed by the exact JSON the core
        # received. This is separate from the provider registry: a string that
        # happens to equal a path's text form must decode to that string, not
        # to the path used earlier in the run.
        self._record_originals: dict[str, Any] = {}
        self._converted_inputs: dict[str, Any] = {}
        self._bound_inputs: dict[str, Any] = {}
        self._exceptions: dict[str, BaseException] = {}
        self._collect()

    @classmethod
    def for_inspection(cls, app: App[Any], argv: Sequence[str]) -> HostAdapter:
        """An adapter that can convert tokens without a terminal or a run."""
        return cls(
            app,
            host=cast("Host", None),
            env={},
            cwd=cast("Path", None),
            argv=argv,
        )

    def decode_inspected(self, values: Mapping[str, Any]) -> dict[str, Any]:
        """Restore the Python objects behind native inspection values.

        A repeatable input is an array of independently converted items, so
        each item can carry its own private conversion token.
        """
        return {name: self._decode_inspected_value(value) for name, value in values.items()}

    def _decode_inspected_value(self, value: Any) -> Any:
        """Restore explicit input tokens without guessing from equal JSON values."""
        converted, original = self._converted_input(value)
        if converted:
            return original
        if isinstance(value, list):
            return [self._decode_inspected_value(item) for item in value]
        if isinstance(value, dict):
            return {name: self._decode_inspected_value(item) for name, item in value.items()}
        return value

    # ---------------------------------------------------------- declarations

    def _collect(self) -> None:
        """Index every body the IR can name, by the module and qualname it carries."""

        def key(fn: Callable[..., Any]) -> tuple[str, str]:
            return (getattr(fn, "__module__", ""), getattr(fn, "__qualname__", ""))

        seen: set[int] = set()
        seen_functions: set[int] = set()

        def register(declaration: Any) -> None:
            # A cycle is a declaration error, not a reason to recurse forever
            # while indexing. The app's own builder reports it afterwards.
            if id(declaration) in seen:
                return
            seen.add(id(declaration))
            fn = getattr(declaration, "fn", None)
            if fn is None:
                return
            function_key = key(fn)
            if id(fn) in seen_functions:
                return
            seen_functions.add(id(fn))
            self._declarations.setdefault(function_key, declaration)
            self._declarations[_transport_key(fn)] = declaration
            for slot in getattr(declaration, "slots", ()):
                dependency = getattr(slot, "dependency", None)
                if dependency is not None:
                    register(dependency)
            dependencies = getattr(declaration, "dependencies", ())
            if callable(dependencies):
                dependencies = dependencies()
            for dependency in dependencies:
                register(dependency)

        def walk_group(group: Any) -> None:
            declared = group.declarations
            for command in declared.commands:
                register(command)
            if declared.own is not None:
                register(declared.own)
            for hook in declared.hooks:
                register(hook)
            for renderer in declared.renderers:
                register(renderer)
            for mount in declared.mounts:
                walk_group(mount.group)

        try:
            walk_group(self.app)
        except StartupError:
            # An app that does not build has no runnable bodies. The IR it
            # writes carries its problems, and the pipeline reports them; there
            # is no context to build and no node map to walk.
            return

        def walk_node(node: Node) -> None:
            self._nodes[tuple(node.path)] = node
            for child in (*node.commands.values(), *node.apps.values()):
                walk_node(child)

        try:
            walk_node(self.app.tree())
        except StartupError:
            return

    def transport_document(self, document: dict[str, Any]) -> dict[str, Any]:
        """Add private body identities to a copy of the public IR document.

        The Python tree and the IR are walked together, so each descriptor is
        annotated with the actual function object rather than with a guess
        based on its readable name. Public callers of ``App.document`` see the
        unchanged document; only the private PyO3 input carries the suffix.
        """
        annotated = copy.deepcopy(document)
        try:
            root = self.app.tree()
        except StartupError:
            return annotated

        def name_body(target: dict[str, Any], declaration: Any) -> None:
            fn = getattr(declaration, "fn", declaration)
            if not callable(fn):
                return
            module = getattr(fn, "__module__", None)
            if module is not None:
                target["module"] = module
            target["qualname"] = _transport_qualname(fn)

        def descriptor(target: dict[str, Any], command: Any) -> None:
            name_body(target, command)
            dependencies = command.dependencies
            for item, dependency in zip(target.get("depends") or (), dependencies, strict=False):
                name_body(item, dependency)

        def walk(node: Node, target: dict[str, Any]) -> None:
            if node.command is not None and isinstance(target.get("command"), dict):
                descriptor(target["command"], node.command)
            hooks = (*node.before, *node.after)
            for hook, item in zip(hooks, target.get("hooks") or (), strict=False):
                name_body(item, hook)
            renderers = node.chain[-1].declarations.renderers
            for renderer, item in zip(renderers, target.get("renderers") or (), strict=False):
                name_body(item, renderer)
            for item in target.get("commands") or ():
                child = node.commands.get(item.get("name"))
                if child is not None and child.command is not None and isinstance(item.get("command"), dict):
                    descriptor(item["command"], child.command)
            for item in target.get("apps") or ():
                child = node.apps.get(item.get("name"))
                if child is not None:
                    walk(child, item)

        walk(root, annotated)
        return annotated

    def declaration(self, module: str, qualname: str) -> Any:
        """The declaration the IR names, or what a missing one means."""
        try:
            return self._declarations[(module, qualname)]
        except KeyError:
            raise RuntimeError(f"the app declares no body {module}:{qualname}") from None

    @staticmethod
    def _factory_identity(path: Sequence[str], param_name: str) -> str:
        """A private, collision-free provider name for one input factory."""
        return "\0".join([*path, param_name])

    def _register_provider(self, target: Callable[..., Any]) -> None:
        """Index a provider and every ``Depends`` in its signature.

        Factory signatures are not part of the command IR, so their nested
        providers have to be registered when the factory is selected. The
        transport key includes the callable identity, just as it does for
        declarations in the public document.
        """
        module, qualname = _transport_key(target)
        key = f"{module}:{qualname}"
        if key in self._providers:
            return
        self._providers[key] = target
        try:
            signature = inspect.signature(target)
        except (TypeError, ValueError):
            return
        for param in signature.parameters.values():
            if isinstance(param.default, Depends):
                self._register_provider(param.default.dependency)

    def default_factory(self, path: list[str], param_name: str) -> str | None:
        """Register and name a selected input's factory for the Rust resolver.

        The public IR has no callable field. This private crossing supplies
        only the identity needed to run the factory through the same provider
        graph as an ordinary ``Depends``; it is not part of a document.
        """
        node = self._nodes.get(tuple(path))
        command = node.command if node is not None else None
        param = next(
            (item for item in (command.inputs if command is not None else ()) if item.name == param_name),
            None,
        )
        if param is None or param.default_factory is None:
            return None
        identity = self._factory_identity(path, param_name)
        key = f"__narthex_default_factory__:{identity}"
        self._providers[key] = param.default_factory
        self._factory_params[key] = param
        return identity

    # ------------------------------------------------------------- context

    def _context(self, cx: Mapping[str, Any]) -> Any:
        """The invocation's real context, built once from the run's facts."""
        if self._inv is not None:
            self._origins_from_cx(cx)
            return self._inv
        raw = dict(cx.get("options") or {})
        raw["overrides"] = json.loads(raw.get("overrides") or "{}")
        options = Options(**raw)
        self._json_mode = options.json
        node = self._nodes.get(tuple(cx.get("path") or ()))
        if node is None or node.command is None:
            raise RuntimeError(f"the run resolved no command at {cx.get('path')!r}")
        invocation = new_invocation(
            self.app,
            node,
            options=options,
            host=self.terminal,
            env=self.env,
            cwd=self.cwd,
            argv=self.argv,
        )
        # Rust writes the dry-run record from the shared plan; Python's own
        # emission would write it a second time.
        invocation.emit_plan = lambda: None  # type: ignore[method-assign]
        if self.app.settings is not None:
            invocation.settings = self.app.settings.load(
                app_name=self.app.name,
                env=self.env,
                cwd=self.cwd,
                overrides=options.overrides,
            )
        self._inv = invocation
        self._origins_from_cx(cx)
        self._forwarder = _PlanForwarder(invocation, cx["plan"])
        return invocation

    def _origins_from_cx(self, cx: Mapping[str, Any]) -> None:
        """Copy the core's settled provenance into the Python invocation."""
        invocation = self._inv
        if invocation is None:
            return
        command = invocation.node.command
        params = {param.name: param for param in command.inputs} if command is not None else {}
        for item in cx.get("origins") or ():
            name = str(item.get("name") or "")
            if not name or any(origin.name == name for origin in invocation.origins):
                continue
            source = str(item.get("source") or "")
            if source == "argv":
                source = "token"
            param = params.get(name)
            invocation.origins.append(Origin(name, cast("Source", source), bool(param.secret) if param is not None else False))

    def _sync_plan(self) -> None:
        if self._forwarder is not None:
            self._forwarder.sync()

    @property
    def records(self) -> list[Any]:
        """The values the invocation wrote itself while a body ran."""
        return list(self._inv.records) if self._inv is not None else []

    # ------------------------------------------------------------ encoding

    def _register(self, original: Any, encoded: Any) -> Any:
        """Keep the Python object beside its encoding, unless JSON already has it."""
        if not _is_json_native(original):
            self._registry[_canonical(encoded)] = original
        return encoded

    def _converted_value(self, value: Any) -> dict[str, str]:
        """Keep a converted Python input beside an opaque native token."""
        encoded = self._encode_json(value)
        key = _canonical(encoded)
        self._converted_inputs[key] = value
        return {"$narthex_converted": key}

    def _bound_value(self, value: Any) -> dict[str, str]:
        """Keep an already converted MCP value without converting it again."""
        encoded = self._encode_json(value)
        key = _canonical(encoded)
        self._bound_inputs[key] = value
        return {"$narthex_bound": key}

    def _converted_input(self, value: Any) -> tuple[bool, Any]:
        """Read either private input token, returning its original object."""
        if not isinstance(value, dict):
            return False, value
        for marker, registry in (("$narthex_converted", self._converted_inputs), ("$narthex_bound", self._bound_inputs)):
            key = value.get(marker)
            if isinstance(key, str) and key in registry:
                return True, registry[key]
        return False, value

    def _encode_json(self, value: Any, path: str = "$") -> Any:
        """The value as Python's JSON codecs write it, remembering the original."""
        encoded = codec.json_of(value, path, encode=self._encode_json)
        return self._register(value, encoded)

    def _encode_text(self, value: Any) -> Any:
        """The value as the run's text mode needs it, remembering the original.

        Scalars JSON already has stay as they are, so the Rust renderers still
        see numbers and booleans as such. What JSON cannot hold keeps a form
        the text renderers can draw: bytes as octets, a non-finite float by
        name, a duration and a secret as the text Python would print.
        """
        if value is None or isinstance(value, (bool, int, str)):
            return value
        if isinstance(value, float):
            if math.isfinite(value):
                return value
            name = "nan" if math.isnan(value) else ("inf" if value > 0 else "-inf")
            return self._register(value, {"$float": name})
        if isinstance(value, bytes):
            return self._register(value, {"$bytes": list(value)})
        if isinstance(value, Secret):
            return self._register(value, codec.text_of(value))
        if isinstance(value, timedelta):
            return self._register(value, str(value))
        text = codec.text_of(value)
        if text is not None:
            return self._register(value, text)
        mapping = as_mapping(value)
        if mapping is not None:
            encoded = {key if isinstance(key, str) else str(key): self._encode_text(item) for key, item in mapping.items()}
            return self._register(value, encoded)
        if isinstance(value, (list, tuple, set, frozenset)):
            encoded_items = [self._encode_text(item) for item in value]
            return self._register(value, encoded_items)
        return self._register(value, str(value))

    def _encode(self, value: Any) -> Any:
        """The value as this run's mode needs it."""
        return self._encode_json(value) if self._json_mode else self._encode_text(value)

    def _encode_provider(self, value: Any) -> dict[str, str]:
        """Wrap a provider value in an opaque token for its trip through core.

        The token is not a rendering form: the host decodes it before giving
        the value to another Python body. Every resolution gets a fresh token,
        including one whose cached JSON value is equal to an earlier one.
        """
        self._provider_serial += 1
        encoded = {"$narthex_provider": str(self._provider_serial)}
        self._registry[_canonical(encoded)] = value
        return encoded

    def _remember_result(self, original: Any, encoded: Any) -> None:
        """Remember the Python objects behind every value a handler can emit.

        Rust emits a returned list's items individually. Remembering only the
        outer list would therefore lose a dataclass or other Python-shaped
        item when its renderer is called. This is result provenance, not an
        equality-based guess about an input: only values produced by the
        handler are entered here.
        """
        if not _is_json_native(original) or isinstance(original, tuple):
            self._record_originals[_canonical(encoded)] = original
        if isinstance(encoded, dict) and isinstance(original, dict):
            for key, item in encoded.items():
                if key in original:
                    self._remember_result(original[key], item)
        elif isinstance(encoded, list) and isinstance(original, (list, tuple)):
            for source, item in zip(original, encoded, strict=False):
                self._remember_result(source, item)

    def _decode(self, value: Any) -> Any:
        """The Python object an encoded value came from, else the JSON value itself."""
        key = _canonical(value)
        # Only an explicit provider token (or a handler result registered
        # below) uses the original-object registries. An ordinary string must
        # not turn back into a Path merely because a path was encoded earlier.
        if key in self._registry and isinstance(value, dict) and "$narthex_provider" in value:
            return self._registry[key]
        if key in self._record_originals:
            return self._record_originals[key]
        if isinstance(value, dict):
            return {name: self._decode(item) for name, item in value.items()}
        if isinstance(value, list):
            return [self._decode(item) for item in value]
        return value

    # ---------------------------------------------------------- exceptions

    def _failure_of(self, exc: BaseException) -> dict[str, Any]:
        """The exception as the failure the taxonomy already defines for it."""
        leaf = first_leaf(exc)
        body = failure_body(exc)
        failure: dict[str, Any] = {
            "kind": body["kind"],
            "code": body["code"],
            "message": body["message"],
            "exit_code": body["exit_code"],
            "hint": body.get("hint"),
            "foreign": not isinstance(leaf, (NarthexError, KeyboardInterrupt, BrokenPipeError, SystemExit)),
            "startup": list(exc.errors) if isinstance(exc, StartupError) else None,
            "cause": ([type(exc.__cause__).__name__, str(exc.__cause__)] if exc.__cause__ is not None else None),
        }
        self._exceptions[_canonical(failure)] = exc
        return failure

    def _exception_of(self, failure: Mapping[str, Any] | None) -> BaseException | None:
        """The exception a failure dict came from, or the framework's own reconstruction."""
        if not failure:
            return None
        original = self._exceptions.get(_canonical(dict(failure)))
        if original is not None:
            return original
        message = str(failure.get("message") or "")
        hint = failure.get("hint")
        code = failure.get("code")
        classes = {"usage": UsageError, "refused": Refused, "not_found": NotFound, "conflict": Conflict}
        cls = classes.get(str(failure.get("kind")))
        if cls is not None:
            return cls(message, hint=hint)
        if code == "StartupError":
            return StartupError(list(failure.get("startup") or [message]))
        if code == "KeyboardInterrupt":
            return KeyboardInterrupt()
        if code == "SystemExit":
            return SystemExit(failure.get("exit_code"))
        if code == "BrokenPipeError":
            return BrokenPipeError(message)
        if code == "CancelledError":
            return asyncio.CancelledError()
        if failure.get("foreign"):
            return RuntimeError(message)
        return NarthexError(message, hint=hint)

    def _outcome_error(self, outcome: Mapping[str, Any]) -> BaseException | None:
        """Rebuild the exception behind a native run outcome's failure payload.

        The Rust facade keeps ``RunOutcome.failure`` as JSON text for its own
        Rust callers; the Python boundary has already decoded records and
        streams, so it decodes this payload here as well.
        """
        failure = outcome.get("failure")
        if isinstance(failure, str):
            failure = json.loads(failure) if failure else None
        return self._exception_of(failure)

    def _cross(self, body: Callable[[], T]) -> T:
        """Run one crossing body, translating any exception into a ``CrossingFailure``."""
        try:
            return body()
        except CrossingFailure:
            raise
        except BaseException as exc:
            raise CrossingFailure(self._failure_of(exc)) from exc

    async def _cross_async(self, body: Callable[[], Any]) -> T:
        """Run a crossing on asyncio and translate errors after it is awaited.

        The invocation marker is the ownership boundary: tasks started by a
        body are drained with that body, rather than leaking into the caller's
        loop or an invocation-owned loop.
        """
        token = self._loop.mark()
        try:
            return cast("T", await _await(body()))
        except CrossingFailure:
            raise
        except BaseException as exc:
            raise CrossingFailure(self._failure_of(exc)) from exc
        finally:
            self._loop.unmark(token)

    # ------------------------------------------------------------ conversion

    def convert(self, path: list[str], param_json: str, raw: str, what: str, item: bool) -> str:
        """Convert one raw token with the declaration's Python converter."""
        return self._cross(lambda: self._convert(path, param_json, raw, what, item))

    def _convert(self, path: list[str], param_json: str, raw: str, what: str, item: bool) -> str:
        node = self._nodes.get(tuple(path))
        command = node.command if node is not None else None
        declared = json.loads(param_json)
        param = next((item for item in (command.inputs if command is not None else ()) if item.name == declared.get("name")), None)
        if param is None:
            raise RuntimeError(f"the run has no input {declared.get('name')!r} at {path!r}")
        annotation = item_type(param.type) if item else param.type
        value = converter.convert(annotation, raw, what=what, converter=param.convert)
        return json.dumps(self._converted_value(value), ensure_ascii=False)

    # ------------------------------------------------------------ crossing 1

    async def call(self, module: str, qualname: str, args_json: str, cx: Mapping[str, Any]) -> str:
        """Run one handler, hook or renderer body with the arguments the pipeline built."""
        return await self._cross_async(lambda: self._call(module, qualname, args_json, cx))

    async def _call(self, module: str, qualname: str, args_json: str, cx: Mapping[str, Any]) -> str:
        invocation = self._context(cx)
        args = json.loads(args_json)
        declaration = self.declaration(module, qualname)
        kind = getattr(declaration, "kind", "")
        if hasattr(declaration, "slots"):
            result = await self._call_command(declaration, args, invocation)
        elif kind == "hook":
            result = declaration.call(
                ctx=invocation.ctx,
                plan=invocation.plan,
                outcome=self._outcome(args.get("outcome"), invocation),
            )
        elif kind == "renderer":
            result = invocation._call_renderer(declaration, self._decode(args.get("value")))
        else:
            result = declaration.fn()
        if inspect.isgenerator(result) or inspect.isasyncgen(result):
            await self._write_stream(result, declaration)
            self._sync_plan()
            return "null"
        if inspect.isawaitable(result):
            result = await result
        self._sync_plan()
        try:
            encoded = self._encode(result)
        except BaseException:
            # Python's ``Invocation.emit`` records the value before it tries
            # to write it, so a value that cannot be encoded is still a
            # record of the run. Rust never sees this one: it failed here.
            invocation.records.append(result)
            raise
        if hasattr(declaration, "slots") and result is not None:
            self._remember_result(result, encoded)
        return json.dumps(encoded, ensure_ascii=False)

    async def _call_command(self, command: Command, args: Mapping[str, Any], invocation: Any) -> Any:
        """The handler's values: inputs decoded, dependencies by their provider's key."""
        values: dict[str, Any] = {}
        dependency_index = 0
        for slot in command.slots:
            if slot.kind == "input" and slot.input is not None:
                values[slot.name] = await self._input_value(slot.input, args.get(slot.name))
            elif slot.kind == "depends" and slot.dependency is not None:
                dependency = slot.dependency
                fn = dependency.fn
                module, qualname = _transport_key(fn)
                provider = f"{module}:{qualname}"
                # The core numbers direct dependencies in declaration order;
                # the suffix keeps two uses of one provider distinct when the
                # second says use_cache=False.
                value_key = f"{provider}#{dependency_index}"
                dependency_index += 1
                if value_key in args:
                    values[slot.name] = self._decode(args[value_key])
                elif provider in self._provided:
                    values[slot.name] = self._provided[provider]
                else:
                    values[slot.name] = self._decode(args.get(provider))
            elif slot.kind == "ctx":
                values[slot.name] = invocation.ctx
            elif slot.kind == "plan":
                values[slot.name] = invocation.plan
        positional, keywords = call_arguments(command, values)
        return command.fn(*positional, **keywords)

    async def _input_value(self, param: Input, value: Any) -> Any:
        """One input as Python sees it, using the provenance the binder settled."""
        converted, original = self._converted_input(value)
        if converted:
            return validate(original, what=param.what, validator=param.validate)
        invocation = self._inv
        origin = next((item for item in invocation.origins if item.name == param.name), None) if invocation is not None else None
        if param.name in self._prompt_answers:
            self._origin(param, "prompt")
            return self._prompt_answers[param.name]
        if origin is not None and origin.source == "default":
            # The IR's default is a JSON-safe transcription (and secrets are
            # masked). A factory resolved by the core arrives as an explicit
            # provider token; decode that object instead of calling the
            # factory a second time. The helper remains for other hosts.
            if param.default_factory is not None and isinstance(value, dict) and "$narthex_provider" in value:
                # The provider crossing validated this value at its input
                # position, including generator cleanup on failure. Do not
                # run a stateful validator a second time in the handler.
                return self._decode(value)
            if param.default_factory is not None:
                resolved = await self._resolve_factory(param.default_factory)
            else:
                resolved = param.default
            return validate(resolved, what=param.what, validator=param.validate)
        if origin is not None and param.repeatable and isinstance(value, list):
            # A repeatable argv value is a list of independently converted
            # items. Decode each provenance token instead of asking the
            # sequence converter to convert the tokens as though they were
            # MCP JSON strings.
            annotation = item_type(param.type)
            decoded: list[Any] = []
            for item in value:
                was_converted, original = self._converted_input(item)
                if was_converted:
                    decoded.append(original)
                else:
                    decoded.append(converter.convert_json(annotation, item, what=param.what, converter=param.convert))
            return validate(decoded, what=param.what, validator=param.validate)
        if origin is not None:
            # Token, environment and prompt values have already been converted
            # by the core's binder. Convert the JSON form back with Python's
            # own converter; never infer the source from equality with a default.
            converted = converter.convert_json(param.type, value, what=param.what, converter=param.convert)
            return validate(converted, what=param.what, validator=param.validate)
        # A host that did not send provenance still gets the old, useful
        # fallback; the Rust host always sends it.
        ir_default = None if param.default_factory is not None else redacted(plain(param.default))
        if not param.required and value == ir_default:
            if param.default_factory is not None:
                resolved = await self._resolve_factory(param.default_factory)
            else:
                resolved = param.default
            self._origin(param, "default")
            return validate(resolved, what=param.what, validator=param.validate)
        if param.env is not None and self.env.get(param.env):
            self._origin(param, "env")
        else:
            self._origin(param, "token")
        converted = converter.convert_json(param.type, value, what=param.what, converter=param.convert)
        return validate(converted, what=param.what, validator=param.validate)

    def _origin(self, param: Input, source: Source) -> None:
        """Record where an input's value came from, once, in declaration order."""
        invocation = self._inv
        if invocation is None:
            return
        if any(origin.name == param.name for origin in invocation.origins):
            return
        invocation.origins.append(Origin(param.name, source, param.secret))

    async def _resolve_factory(self, factory: Callable[..., Any]) -> Any:
        """A default factory, resolved the way a dependency is: the context if it asks."""
        factory = self.app.dependency_overrides.get(factory, factory)
        signature = inspect.signature(factory)
        hints = hints_of(factory) or {}
        kwargs: dict[str, Any] = {}
        for param in signature.parameters.values():
            if is_context(hints.get(param.name)):
                kwargs[param.name] = self._inv.ctx
            elif is_plan(hints.get(param.name)):
                kwargs[param.name] = self._inv.plan
            elif isinstance(param.default, Depends):
                raise RuntimeError(
                    f"a default factory {getattr(factory, '__name__', factory)!r} takes a dependency; "
                    "the native path resolves factories with the context only"
                )
        result = factory(**kwargs)
        if inspect.isawaitable(result):
            result = await result
        return result

    async def _write_stream(self, result: Any, command: Command) -> None:
        """A handler that yields: each record goes out through the invocation, as Python's does."""
        shape = command.returns.record
        if inspect.isasyncgen(result):
            try:
                async for value in result:
                    self._inv.emit(value, shape=shape)
            finally:
                await result.aclose()
            return
        try:
            for value in result:
                self._inv.emit(value, shape=shape)
        finally:
            result.close()

    def _outcome(self, value: Mapping[str, Any] | None, invocation: Any) -> Outcome:
        """The after hook's outcome: every record so far, and the failure if there is one."""
        if not value:
            return Outcome(0, list(invocation.records), None)
        records = list(invocation.records) + [self._decode(item) for item in value.get("records") or []]
        return Outcome(int(value.get("exit_code") or 0), records, self._exception_of(value.get("error")))

    # ------------------------------------------------------------ crossing 2

    async def provide(
        self,
        module: str,
        qualname: str,
        phase: str,
        args_json: str,
        cx: Mapping[str, Any],
    ) -> Any:
        """Run one provider body: its signature first, then its value and its unwind."""
        return await self._cross_async(lambda: self._provide(module, qualname, phase, args_json, cx))

    async def _validate_factory_value(
        self,
        param: Input | None,
        value: Any,
        dispose: Callable[[str | None], Any] | None = None,
    ) -> None:
        """Validate a factory at its input position, unwinding if it fails."""
        if param is None:
            return
        try:
            validate(value, what=param.what, validator=param.validate)
        except BaseException as exc:
            failure = self._failure_of(exc)
            if dispose is not None:
                cleanup = await _await(dispose(json.dumps(failure, ensure_ascii=False)))
                if cleanup is not None:
                    raise CrossingFailure(json.loads(cleanup)) from None
            raise

    async def _provide(self, module: str, qualname: str, phase: str, args_json: str, cx: Mapping[str, Any]) -> Any:
        self._context(cx)
        key = f"{module}:{qualname}"
        factory_param = self._factory_params.get(key)
        original = self._providers.get(key)
        if original is None:
            declaration = self.declaration(module, qualname)
            original = declaration.fn
        target = self.app.dependency_overrides.get(original, original)
        self._register_provider(target)
        name = getattr(target, "__name__", key)
        if phase == "plan":
            return json.dumps(self._plan_of(target))
        args = json.loads(args_json)
        kwargs = self._provider_arguments(target, args)
        result = target(**kwargs)
        if inspect.isasyncgenfunction(target):
            agen = result
            try:
                value = await agen.__anext__()
            except StopAsyncIteration:
                raise RuntimeError(f"dependency {name} did not yield") from None
            self._sync_plan()
            dispose = self._async_disposer(agen, name)
            await self._validate_factory_value(factory_param, value, dispose)
            self._provided[key] = value
            return {"value": self._encode_provider(value), "disposer": dispose}
        if inspect.isgeneratorfunction(target):
            generator = result
            try:
                value = next(generator)
            except StopIteration:
                raise RuntimeError(f"dependency {name} did not yield") from None
            self._sync_plan()
            dispose = self._sync_disposer(generator, name)
            await self._validate_factory_value(factory_param, value, dispose)
            self._provided[key] = value
            return {"value": self._encode_provider(value), "disposer": dispose}
        if inspect.isawaitable(result):
            result = await result
        self._sync_plan()
        await self._validate_factory_value(factory_param, result)
        self._provided[key] = result
        return {"value": self._encode_provider(result), "disposer": None}

    def _plan_of(self, target: Callable[..., Any]) -> list[dict[str, Any]]:
        """What the body asks for: other providers, the context, the plan."""
        try:
            source = target.__init__ if inspect.isclass(target) else target
            signature = inspect.signature(target)
            hints = hints_of(source) or {}
        except (TypeError, ValueError):
            # Some built-in factories (notably dict, str and int) are
            # callable but have no readable signature. They need no injected
            # arguments, so they are ordinary zero-argument providers.
            return []
        entries: list[dict[str, Any]] = []
        for param in signature.parameters.values():
            if isinstance(param.default, Depends):
                dependency = param.default.dependency
                entries.append(
                    {
                        "name": param.name,
                        "need": [
                            *_transport_key(dependency),
                            param.default.use_cache,
                        ],
                    }
                )
            elif is_context(hints.get(param.name)):
                entries.append({"name": param.name, "need": "ctx"})
            elif is_plan(hints.get(param.name)):
                entries.append({"name": param.name, "need": "plan"})
        return entries

    def _provider_arguments(self, target: Callable[..., Any], args: Mapping[str, Any]) -> dict[str, Any]:
        """The run phase's arguments: resolved values, with ctx and plan substituted."""
        try:
            source = target.__init__ if inspect.isclass(target) else target
            signature = inspect.signature(target)
            hints = hints_of(source) or {}
        except (TypeError, ValueError):
            return {}
        kwargs: dict[str, Any] = {}
        for param in signature.parameters.values():
            if is_context(hints.get(param.name)):
                kwargs[param.name] = self._inv.ctx
            elif is_plan(hints.get(param.name)):
                kwargs[param.name] = self._inv.plan
            elif param.name not in args:
                continue
            elif isinstance(param.default, Depends):
                dependency = param.default.dependency
                module, qualname = _transport_key(dependency)
                key = f"{module}:{qualname}"
                # The run phase already carries this exact resolution. Prefer
                # its token over the provider-name cache: a fresh resolution
                # must not accidentally reuse the cached object.
                if param.name in args:
                    kwargs[param.name] = self._decode(args[param.name])
                elif key in self._provided:
                    kwargs[param.name] = self._provided[key]
            else:
                kwargs[param.name] = self._decode(args[param.name])
        return kwargs

    def _sync_disposer(self, generator: Any, name: str) -> Callable[[str | None], str | None]:
        """Unwind a generator provider: throw the run's failure in, or resume it once."""

        def dispose(error_json: str | None) -> str | None:
            error = self._exception_of(json.loads(error_json)) if error_json else None
            try:
                if error is not None:
                    generator.throw(error)
                else:
                    next(generator)
                    raise RuntimeError(f"dependency {name} yielded more than once")
            except (StopIteration, StopAsyncIteration):
                return None
            except BaseException as exc:
                return json.dumps(self._failure_of(exc))
            return None

        return dispose

    def _async_disposer(self, agen: Any, name: str) -> Callable[[str | None], Any]:
        """Unwind an async generator provider on the run's loop."""

        def dispose(error_json: str | None) -> Any:
            error = self._exception_of(json.loads(error_json)) if error_json else None

            async def unwind() -> str | None:
                token = self._loop.mark()
                try:
                    try:
                        if error is not None:
                            await agen.athrow(error)
                        else:
                            await agen.__anext__()
                            raise RuntimeError(f"dependency {name} yielded more than once")
                    except (StopIteration, StopAsyncIteration):
                        return None
                    except BaseException as exc:
                        return json.dumps(self._failure_of(exc))
                    return None
                finally:
                    self._loop.unmark(token)

            return unwind()

        return dispose

    # ------------------------------------------------------------ crossing 3

    async def ask(self, question_json: str, cx: Mapping[str, Any]) -> str:
        """Put one question to the Python host and answer with what it answered."""
        return await self._cross_async(lambda: self._ask(question_json, cx))

    async def _ask(self, question_json: str, cx: Mapping[str, Any]) -> str:
        self._context(cx)
        question = json.loads(question_json)
        param = self._input_named(question.get("what"))
        if param is not None:
            spec = prompt_spec(param)
        else:
            default = question.get("default")
            spec = PromptSpec(
                label=str(question.get("label") or ""),
                kind=question.get("kind") or "text",
                what=str(question.get("what") or ""),
                choices=tuple(question.get("choices") or ()),
                default=UNSET if default is None else default,
                type=question.get("type") or str,
                secret=bool(question.get("secret")),
            )
        answer = await _await(self.terminal.ask(spec))
        if param is not None:
            self._prompt_answers[param.name] = answer
            self._origin(param, "prompt")
        return json.dumps(self._encode_text(answer), ensure_ascii=False)

    def _input_named(self, what: Any) -> Input | None:
        """The input of the running command a question names, when there is one."""
        invocation = self._inv
        if invocation is None or what is None:
            return None
        command: Command | None = invocation.node.command
        if command is None:
            return None
        for param in command.inputs:
            if param.what == what:
                return param
        return None

    # ------------------------------------------------------- host callbacks

    async def view(self, value_json: str, cx: Mapping[str, Any]) -> str:
        """Draw a built-in record through the app's own output port."""
        return await self._cross_async(lambda: self._view(value_json, cx))

    def _view(self, value_json: str, cx: Mapping[str, Any]) -> str:
        invocation = self._context(cx)
        return cast("str", invocation.output.view(self._decode(json.loads(value_json))))

    async def help(self, path: list[str], asked: bool, cx: Mapping[str, Any]) -> str | None:
        """Render help with the app's Jinja templates and output port."""
        return await self._cross_async(lambda: self._help(path, asked, cx))

    def _help(self, path: list[str], asked: bool, cx: Mapping[str, Any]) -> str | None:
        node = self._nodes.get(tuple(path))
        if node is None:
            raise RuntimeError(f"the run resolved no node at {path!r}")
        from ..output.help import HELP_TEMPLATE, render_help

        template = HELP_TEMPLATE
        for group in node.chain:
            named = getattr(group, "help_template", None)
            if named is not None:
                template = named
        text = render_help(node, templates=template_dirs(node), template=template)
        return self.app.output.for_terminal(self.terminal).help(text)

    def configure(self, no_input: bool, no_color: bool) -> None:
        """The root switches, applied to the Python terminal as well as the core."""
        self.terminal.configure(no_input=no_input, no_color=no_color)

    def finish(self) -> None:
        """Leave the Python terminal clean; the run closes its loop separately."""
        self.terminal.finish()

    def close(self) -> None:
        """Drain this invocation and close only its owned loop."""
        self._loop.close()

    async def aclose(self) -> None:
        """Drain without blocking or closing the caller's running loop."""
        await self._loop.aclose()


# -------------------------------------------------------------------- entry


def _layout_of(app: App[Any]) -> str:
    """The layout the app draws with: rich when its output is Rich's, plain otherwise."""
    try:
        from ..output.rich import RichOutput
    except ImportError:
        return "plain"
    return "rich" if isinstance(app.output, RichOutput) else "plain"


def _native_result(adapter: HostAdapter, outcome: Mapping[str, Any], host: Host) -> NativeResult:
    """Decode one native outcome and put its streams back on the host."""
    stdout = str(outcome["stdout"])
    stderr = str(outcome["stderr"])
    if stdout and host.stdout is not None:
        host.stdout.write(stdout)
    if stderr and host.stderr is not None:
        host.stderr.write(stderr)
    host.flush()
    records = adapter.records
    records.extend(adapter._decode(item) for item in json.loads(outcome["records"]))
    error = adapter._outcome_error(outcome)
    return NativeResult(
        exit_code=int(outcome["exit_code"]),
        records=records,
        stdout=stdout,
        stderr=stderr,
        error=error,
    )


def _sync_outcome(outcome: Any) -> Mapping[str, Any]:
    """Reject an accidental nested-loop call with the old, useful error."""
    if inspect.isawaitable(outcome):
        if inspect.iscoroutine(outcome):
            outcome.close()
        raise RuntimeError("a native invocation cannot block its own running event loop")
    return cast("Mapping[str, Any]", outcome)


def _invocation_loop(
    event_loop: asyncio.AbstractEventLoop | None,
) -> tuple[asyncio.AbstractEventLoop, bool, asyncio.AbstractEventLoop | None]:
    """Return the invocation loop, its ownership, and the prior policy loop."""
    if event_loop is not None:
        if event_loop.is_running():
            raise RuntimeError("a synchronous native invocation cannot use a running event loop; use drive")
        return event_loop, False, None
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            previous = asyncio.get_event_loop()
        except RuntimeError:
            previous = None
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop, True, previous
    raise RuntimeError("a synchronous native invocation cannot run inside an event loop; use drive")


def run_native(
    app: App[Any],
    argv: Sequence[str],
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    event_loop: asyncio.AbstractEventLoop | None = None,
) -> NativeResult:
    """Run one command line through the Rust core and the Python Host.

    The streams the core writes are appended to the host's own streams after
    the run, so Python-side writes (prompts, console lines, a handler that
    emits as it goes) keep their order beside them. The records are the
    invocation's own emissions followed by the core's, in write order.
    """
    import narthex_native

    # Completion is the shell service's own Python-owned surface. The public
    # engine answers it before building or resolving the command tree; keep
    # that entry here rather than sending a shell probe through argv binding.
    if argv and argv[0] == "__complete":
        code = app.shell.complete_line(app, list(argv[1:]), host=host, env=env, cwd=cwd)
        host.finish()
        return NativeResult(exit_code=code, records=[], stdout="", stderr="")

    document = app.document()
    event_loop, loop_owned, previous_event_loop = _invocation_loop(event_loop)
    adapter = HostAdapter(
        app,
        host=host,
        env=env,
        cwd=cwd,
        argv=argv,
        event_loop=event_loop,
        loop_owned=loop_owned,
        previous_event_loop=previous_event_loop,
    )
    token = adapter._loop.mark()
    try:
        document = adapter.transport_document(document)
        outcome: Any = narthex_native.run(
            json.dumps(document, ensure_ascii=False),
            list(argv),
            env=dict(env),
            version=app.version or None,
            host=narthex_native.PyHost(adapter),
            width=host.width,
            tty=host.tty,
            interactive=host.interactive,
            color=host.color,
            unicode=host.unicode,
            layout=_layout_of(app),
            event_loop=event_loop,
        )
        outcome = _sync_outcome(outcome)
    finally:
        try:
            adapter.close()
        finally:
            adapter._loop.unmark(token)
    return _native_result(adapter, outcome, host)


def _options_payload(options: Options) -> dict[str, Any]:
    """The root options as the native binding's JSON shape."""
    return {
        "json": options.json,
        "table": options.table,
        "dry_run": options.dry_run,
        "no_input": options.no_input,
        "yes": options.yes,
        "debug": options.debug,
        "no_color": options.no_color,
        "overrides": dict(options.overrides),
    }


def run_bound_native(
    app: App[Any],
    node: Node,
    given: Mapping[str, Any],
    options: Options,
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    event_loop: asyncio.AbstractEventLoop | None = None,
    report_failures: bool = False,
) -> NativeResult:
    """Run an already converted input map through the native pipeline."""
    import narthex_native

    # MCP supplies converted values, not a command line. Keep the invocation
    # argv empty; `node.path` is solely the native binding's command identity.
    document = app.document()
    event_loop, loop_owned, previous_event_loop = _invocation_loop(event_loop)
    adapter = HostAdapter(
        app,
        host=host,
        env=env,
        cwd=cwd,
        argv=(),
        event_loop=event_loop,
        loop_owned=loop_owned,
        previous_event_loop=previous_event_loop,
    )
    token = adapter._loop.mark()
    try:
        document = adapter.transport_document(document)
        bound = {name: adapter._bound_value(value) for name, value in given.items()}
        outcome: Any = narthex_native.run_bound(
            json.dumps(document, ensure_ascii=False),
            list(node.path),
            json.dumps(bound, ensure_ascii=False),
            json.dumps(_options_payload(options), ensure_ascii=False),
            env=dict(env),
            host=narthex_native.PyHost(adapter),
            width=host.width,
            tty=host.tty,
            interactive=host.interactive,
            color=host.color,
            unicode=host.unicode,
            layout=_layout_of(app),
            report_failures=report_failures,
            event_loop=event_loop,
        )
        outcome = _sync_outcome(outcome)
    finally:
        try:
            adapter.close()
        finally:
            adapter._loop.unmark(token)
    return _native_result(adapter, outcome, host)


async def drive_bound(
    app: App[Any],
    node: Node,
    given: Mapping[str, Any],
    options: Options,
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    report_failures: bool = False,
) -> NativeResult:
    """Async counterpart of :func:`run_bound_native`, on the caller's loop."""
    import narthex_native

    loop = asyncio.get_running_loop()
    document = app.document()
    adapter = HostAdapter(app, host=host, env=env, cwd=cwd, argv=(), event_loop=loop)
    token = adapter._loop.mark()
    try:
        document = adapter.transport_document(document)
        bound = {name: adapter._bound_value(value) for name, value in given.items()}
        outcome: Any = narthex_native.run_bound(
            json.dumps(document, ensure_ascii=False),
            list(node.path),
            json.dumps(bound, ensure_ascii=False),
            json.dumps(_options_payload(options), ensure_ascii=False),
            env=dict(env),
            host=narthex_native.PyHost(adapter),
            width=host.width,
            tty=host.tty,
            interactive=host.interactive,
            color=host.color,
            unicode=host.unicode,
            layout=_layout_of(app),
            report_failures=report_failures,
            event_loop=loop,
        )
        outcome = await _await(outcome)
    finally:
        try:
            await adapter.aclose()
        finally:
            adapter._loop.unmark(token)
    return _native_result(adapter, outcome, host)


def cli(
    app: App[Any],
    argv: Sequence[str],
    *,
    stdout: Any,
    stderr: Any,
    stdin: Any,
    env: Mapping[str, str],
    cwd: Path,
    interactive: bool | None,
    tty: bool | None = None,
) -> tuple[int, list[Any]]:
    """Run the public synchronous entry through the private Rust engine."""
    from ..output.failures import report
    from .host import TerminalHost

    host = TerminalHost(stdin=stdin, stdout=stdout, stderr=stderr, env=env, interactive=interactive, tty=tty)
    error: BaseException | None = None
    try:
        result = run_native(app, argv, host=host, env=env, cwd=cwd)
        return result.exit_code, result.records
    except KeyboardInterrupt as exc:
        error = exc
    except asyncio.CancelledError:
        error = KeyboardInterrupt()
    except BaseException as exc:
        error = exc
    host.finish()
    code = report(
        app.name,
        error if error is not None else RuntimeError("the native invocation failed"),
        json_mode=False,
        stream=stderr,
        output=app.output.for_terminal(host),
    )
    return code, []


async def drive(
    app: App[Any],
    argv: Sequence[str],
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
) -> tuple[int, list[Any]]:
    """Run the public asynchronous entry on the caller's event loop.

    The native entry returns an awaitable when it finds this running loop.
    Rust drives the core on Tokio while Python bodies and their futures stay
    on this loop; no worker-thread fallback or nested loop is involved.
    """
    import narthex_native

    if argv and argv[0] == "__complete":
        code = app.shell.complete_line(app, list(argv[1:]), host=host, env=env, cwd=cwd)
        host.finish()
        return code, []

    loop = asyncio.get_running_loop()
    document = app.document()
    adapter = HostAdapter(app, host=host, env=env, cwd=cwd, argv=argv, event_loop=loop)
    token = adapter._loop.mark()
    try:
        document = adapter.transport_document(document)
        outcome: Any = narthex_native.run(
            json.dumps(document, ensure_ascii=False),
            list(argv),
            env=dict(env),
            version=app.version or None,
            host=narthex_native.PyHost(adapter),
            width=host.width,
            tty=host.tty,
            interactive=host.interactive,
            color=host.color,
            unicode=host.unicode,
            layout=_layout_of(app),
            event_loop=loop,
        )
        outcome = await _await(outcome)
    finally:
        try:
            await adapter.aclose()
        finally:
            adapter._loop.unmark(token)
    result = _native_result(adapter, outcome, host)
    return result.exit_code, result.records
