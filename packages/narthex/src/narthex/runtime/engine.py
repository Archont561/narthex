"""The engine: one invocation from tokens to records and an exit code.

The pipeline is one coroutine: resolve the node, parse with argparse, create the
context, merge the settings, run the app's before hooks, prompt for the inputs
that are missing, resolve the command's dependencies, call the handler, write
the returned value as the last record, unwind the ``yield`` dependencies, run
the app's after hooks.

Nothing here prints a failure. A ``Result`` carries the error, and the
caller decides how to report it: ``drive`` writes it to the host's stderr,
an MCP server turns it into a tool error.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from typing import TYPE_CHECKING, Any, TextIO

from ..core.conversion import convert, validate
from ..core.declarations.command import Command, call_arguments
from ..core.declarations.command_hook import Outcome
from ..core.errors import UsageError, exit_code_of
from ..core.origin import Origin, Source
from ..core.vocabulary import COMPLETE, VERSION_FLAG
from ..output.failures import report
from ..output.help import HELP_TEMPLATE, render_help
from .argv import options_in, parse, resolve
from .argv.vocabulary import END_OF_OPTIONS
from .depends import Resolver
from .host import TerminalHost
from .invocation import Invocation, Result, new_invocation, prompt_spec, template_dirs

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from ..app import App
    from ..core.tree import Node
    from .models import Options
    from .ports import Host


def _help_of(root: App[Any], node: Node, host: Host) -> Callable[[], str]:
    """How to render the help of ``node``, for a ``Result`` that may never need to."""

    def render() -> str:
        return help_text(root, node, host)

    return render


def help_text(root: App[Any], node: Node, host: Host) -> str:
    """The help of one node: rendered with the template the apps it belongs to name, laid out for the terminal of this invocation.

    The template directories of the nearest app are searched first, then
    the ones further out, and a template the nearest app names wins over
    one named further out.
    """
    template = HELP_TEMPLATE
    for group in node.chain:
        named = getattr(group, "help_template", None)
        if named is not None:
            template = named
    text = render_help(node, templates=template_dirs(node), template=template)
    return root.output.for_terminal(host).help(text)


def _help_tree(root: App[Any], result: Result) -> str:
    """The help of a node as one JSON object, for a caller that asked for JSON and got help instead of a record.

    A help flag and a group that names no command are different answers to
    different questions: ``asked`` is true only for the first. Both carry the
    commands and sub-apps of the node, so a consumer never has to parse the
    help text to find out what it could have run.
    """
    node = result.node
    if node is None:
        raise RuntimeError("a help answer must include the node it points to")
    return (
        json.dumps(
            {
                "help": {
                    "app": root.name,
                    "node": list(node.path),
                    "asked": result.help_asked,
                    "usage": " ".join(node.path) + (" [<command>] [options]" if node.is_app else " [options]"),
                    "commands": sorted(node.commands),
                    "apps": sorted(node.apps),
                }
            },
            ensure_ascii=False,
        )
        + "\n"
    )


async def _complete(inv: Invocation, command: Command, given: Mapping[str, Any], resolver: Resolver) -> dict[str, Any]:
    """The values of every input -- what was given, what is asked for, what is defaulted -- and where each came from.

    Precedence is the order of ``SOURCES``: a token beats
    the environment named by ``env=``, which beats the default, and a prompt is
    what a required input falls back to. Each input's source is recorded in
    ``inv.origins`` with no value in it, so ``ctx.origin`` can answer for it.
    """
    values: dict[str, Any] = {}
    for param in command.inputs:
        source: Source
        if param.name in given:
            value = given[param.name]
            source = "token"
        elif param.env is not None and inv.env.get(param.env):
            # An empty variable is unset, not "": ``FOO= demo`` is how a shell says
            # nothing, and reading it as "" would make a wrapper unable to clear a
            # variable without unsetting it. A caller that wants "" passes --flag=.
            # doc-18 §6: argv, then a non-empty variable, then the default.
            value = convert(param.type, inv.env[param.env], what=param.env, converter=param.convert)
            values[param.name] = validate(value, what=param.what, validator=param.validate)
            inv.origins.append(Origin(param.name, "env", param.secret))
            continue
        elif param.required:
            # The host applies the field's own conversion and rule, so that it can ask again.
            values[param.name] = inv.host.ask(prompt_spec(param))
            inv.origins.append(Origin(param.name, "prompt", param.secret))
            continue
        elif param.default_factory is not None:
            # A factory is resolved as a dependency is, so it may take the context. Every input gets its own value.
            value = await resolver.resolve(param.default_factory, use_cache=False)
            source = "default"
        else:
            value = param.default
            source = "default"
        values[param.name] = validate(value, what=param.what, validator=param.validate)
        inv.origins.append(Origin(param.name, source, param.secret))
    return values


async def _write_result(inv: Invocation, command: Command, result: Any) -> None:
    """Write what the handler returned: one record, or -- for a handler that yields -- each record as it is produced.

    A generator is iterated here rather than in the handler so that every record
    takes the same road out (``emit``), and it is closed on the way out whether
    the loop finished or a caller interrupted it.
    """
    shape = command.returns.record
    if not inspect.isasyncgen(result) and not inspect.isgenerator(result):
        if result is not None:
            inv.emit(result, shape=shape)
        return
    if inspect.isasyncgen(result):
        iterator: Any = result
        try:
            async for value in iterator:
                inv.emit(value, shape=shape)
        finally:
            await iterator.aclose()
        return
    generator: Any = result
    try:
        for value in generator:
            inv.emit(value, shape=shape)
    finally:
        generator.close()


async def run_command(
    root: App[Any],
    node: Node,
    given: Mapping[str, Any],
    options: Options,
    *,
    host: Host,
    env: Mapping[str, str],
    cwd: Path,
    argv: Sequence[str] = (),
) -> Result:
    """Run one command with its inputs already converted. Never raises for a failure: it returns it."""
    command = node.command
    if command is None:
        return Result(0, [], options, help_of=lambda: help_text(root, node, host), node=node, help_asked=False)
    try:
        inv = new_invocation(root, node, options=options, host=host, env=env, cwd=cwd, argv=argv)
    except BaseException as exc:
        return Result(exit_code_of(exc), [], options, exc)
    ctx = inv.ctx
    host.configure(no_input=options.no_input, no_color=options.no_color)
    resolver = Resolver(ctx=ctx, plan=inv.plan, overrides=root.dependency_overrides)
    error: BaseException | None = None
    try:
        known = {param.name for param in command.inputs}
        for name in given:
            if name not in known:
                raise UsageError(f"unknown argument {name!r}")
        if root.settings is not None:
            inv.settings = root.settings.load(app_name=root.name, env=env, cwd=cwd, overrides=options.overrides)
        for hook in node.before:
            await hook.call(ctx=ctx, plan=inv.plan)
        values = await _complete(inv, command, given, resolver)
        for slot in command.slots:
            if slot.kind == "depends" and slot.dependency is not None:
                values[slot.name] = await resolver.resolve(slot.dependency.fn, use_cache=slot.dependency.use_cache)
            elif slot.kind in ("ctx", "plan"):
                values[slot.name] = ctx if slot.kind == "ctx" else inv.plan
        args, kwargs = call_arguments(command, values)
        result = command.fn(*args, **kwargs)
        if inspect.isawaitable(result):
            result = await result
        await _write_result(inv, command, result)
    except BaseException as exc:
        error = exc
    error = await resolver.aclose(error)
    outcome = Outcome(exit_code_of(error) if error is not None else 0, inv.records, error)
    for hook in node.after:
        try:
            await hook.call(ctx=ctx, plan=inv.plan, outcome=outcome)
        except BaseException as exc:
            if error is None:
                error = exc
    if error is not None:
        return Result(exit_code_of(error), inv.records, options, error, ctx)
    return Result(0, inv.records, options, None, ctx)


async def invoke(root: App[Any], argv: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> Result:
    """Resolve, parse and run one command line. Never raises for a failure: it returns it."""
    tokens = list(argv)
    options = options_in(tokens)
    host.configure(no_input=options.no_input, no_color=options.no_color)
    try:
        tree = root.tree()
    except BaseException as exc:
        return Result(exit_code_of(exc), [], options, exc)
    try:
        resolved = resolve(tree, tokens)
        if resolved.help or resolved.node.command is None:
            return Result(
                0,
                [],
                options,
                help_of=_help_of(root, resolved.node, host),
                node=resolved.node,
                help_asked=resolved.help,
            )
        parsed = parse(resolved.node.command, resolved.tokens)
    except BaseException as exc:
        return Result(exit_code_of(exc), [], options, exc)
    return await run_command(root, resolved.node, parsed.values, parsed.options, host=host, env=env, cwd=cwd, argv=tokens)


def version_flag(argv: Sequence[str]) -> bool:
    """Whether a line asks for ``--version`` before its first ``--``.

    Like ``--help``, it is asked of the root and needs nothing built. After the
    first ``--`` it is a value like any other (doc-18 §3).
    """
    for token in argv:
        if token == END_OF_OPTIONS:
            return False
        if token == VERSION_FLAG:
            return True
    return False


async def drive(root: App[Any], argv: Sequence[str], *, host: Host, env: Mapping[str, str], cwd: Path) -> tuple[int, list[Any]]:
    """Run one command line and report its failure on the host's stderr."""
    if argv and argv[0] == COMPLETE:
        code = root.shell.complete_line(root, argv[1:], host=host, env=env, cwd=cwd)
        host.finish()
        return code, []
    # ``--version`` is answered before anything is run and before anything is
    # constructed: a launcher can answer it from the manifest, and here it is the
    # root's declaration read alone (doc-15, F004, doc-13 §3).
    if version_flag(argv) and host.stdout is not None:
        host.stdout.write(f"{root.name} {root.version or 'unknown'}\n")
        host.finish()
        return 0, []
    result = await invoke(root, argv, host=host, env=env, cwd=cwd)
    if result.help_of is not None:
        out = host.stdout
        if out is not None:
            # The JSON document is built from the node alone: a caller that asked for
            # JSON never needs a template, so a missing Jinja2 cannot break it.
            out.write(_help_tree(root, result) if result.options.json else (result.help_text() or ""))
        host.finish()
        return 0, []
    code = 0
    if result.error is not None:
        code = report(
            root.name,
            result.error,
            json_mode=result.options.json,
            debug=result.options.debug,
            ctx=result.ctx,
            stream=host.stderr,
            output=root.output.for_terminal(host),
        )
    host.finish()
    return code, result.records


def cli(
    root: App[Any],
    argv: Sequence[str],
    *,
    stdout: TextIO,
    stderr: TextIO,
    stdin: TextIO,
    env: Mapping[str, str],
    cwd: Path,
    interactive: bool | None,
    tty: bool | None = None,
) -> tuple[int, list[Any]]:
    """Run one command line on the calling thread's own event loop."""
    host = TerminalHost(stdin=stdin, stdout=stdout, stderr=stderr, env=env, interactive=interactive, tty=tty)
    try:
        return asyncio.run(drive(root, argv, host=host, env=env, cwd=cwd))
    except KeyboardInterrupt as exc:
        error: BaseException = exc
    except asyncio.CancelledError:
        error = KeyboardInterrupt()
    except BaseException as exc:
        error = exc
    host.finish()
    return report(root.name, error, json_mode=False, stream=stderr, output=root.output.for_terminal(host)), []
