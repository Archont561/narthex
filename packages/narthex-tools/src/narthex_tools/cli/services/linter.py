"""The linter: what is not solid about an app.

Rules are objects. Each says which shapes it applies to and what it finds in
one, so a rule is written once and runs on whatever it is about:
``lint_app(root)`` walks what an app declares and asks every shape, and
``lint(document)`` does the same for a serialized app, which it reads back as
shapes. A document written elsewhere is linted by the same rules.

Two kinds of rule. The first reads a command as it is declared: one with no
docstring, an input with no help, a required argument that is untyped. The
second reads the source of the handler, parsed with ``ast``: what a handler
must not do because the engine owns it — printing to the process, prompting
for itself, starting its own event loop, reading ``sys.argv`` — and the
mistakes that bite a handler: a default that every invocation shares, a bare
``except``.

A third question is about the project rather than a shape: whether a committed
``narthex.json`` still says what the code says. That is rule C001, reported
under ``manifest-or-stale``, and it is not in ``RULES`` -- ``stale_manifest``
says why.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING, Any, TypeGuard, cast

from narthex.core.declarations.base import Shape
from narthex.core.declarations.command import Command
from narthex.core.declarations.serialized import SerializedCommand
from narthex.core.errors import StartupError
from narthex.core.problems import Finding, LintAt, Problem
from narthex.core.reflect import instance_of, type_name
from narthex.core.rules import RuleSet
from narthex.core.serialize import version, walk
from narthex.core.vocabulary import valid_name
from narthex.utils import listed, text
from narthex_tools.cli.contracts.models import Report
from narthex_tools.cli.services import manifest

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

    from narthex.app import App
    from narthex.core.declarations.group import CommandGroup

#: The nodes a finding is reported at: those that carry a line number.
Located = ast.expr | ast.stmt | ast.ExceptHandler


def is_command(shape: Shape) -> TypeGuard[Command | SerializedCommand]:
    """True for a shape that is a command: one declared, or one read back from its descriptor."""
    return isinstance(shape, (Command, SerializedCommand))


class CommandRule:
    """A rule about a command, declared or read back from a descriptor."""

    def applies(self, shape: Shape) -> bool:
        """True for a command, whether it was declared or read back from a descriptor."""
        return is_command(shape)


class RootName:
    """An app whose name is not a command name cannot be typed."""

    name = "root-name"

    def applies(self, shape: Shape) -> bool:
        """True for an app or a group: the shapes whose name is typed."""
        return shape.kind in ("app", "group")

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding when the name of ``shape`` is not a command name."""
        if not valid_name(shape.name):
            yield at.finding(
                shape,
                self.name,
                "is not a valid command name: it must start with a letter or digit and have no spaces",
            )


class Documentation(CommandRule):
    """A command with no docstring shows nothing in its help."""

    name = "docstring"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding when the command has no docstring."""
        if not is_command(shape) or shape.summary:
            return
        source = at.source
        defined = source.line_of(source.function) if source is not None and source.function is not None else None
        yield at.finding(shape, self.name, "has no docstring, so its help shows nothing", line=_line(shape, defined))


class InputHelp(CommandRule):
    """An input with no help text is a mystery to whoever reads ``--help``."""

    name = "input-help"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding for every input that has no help text, no prompt and is not required."""
        if not is_command(shape):
            return
        for item in shape.inputs:
            if not item.help and not item.prompt and not item.required:
                yield at.finding(
                    shape,
                    self.name,
                    f"input {item.what} has no help text; give it Option(help=...) or Argument(help=...)",
                    line=_line(shape, at.arg_line(item.name)),
                )


class FieldDeclaresNothing(CommandRule):
    """A handler that declares its inputs with ``Field`` has not picked a side: an option or an argument.

    ``Field`` is what a settings model uses, and what every handler used before
    ``Option`` and ``Argument`` existed. It still works; the finding asks the
    one person who can say which it is -- the author -- to say it.
    """

    name = "field-in-handler"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding for every input a handler declared with ``Field``, naming the one to use instead."""
        if not is_command(shape):
            return
        for item in shape.inputs:
            if item.declared != "Field":
                continue
            wanted = "Argument" if item.positional else "Option"
            yield at.finding(
                shape,
                self.name,
                f"input {item.what} is declared with Field(...), which a settings model uses; a handler declares it with {wanted}(...)",
                line=_line(shape, at.arg_line(item.name)),
            )


class SecretOnTheCommandLine(CommandRule):
    """A secret with no environment variable and no prompt can only be typed, where ``ps`` and the shell history read it.

    The framework masks a secret everywhere *it* writes -- help, the IR, a
    record, an error -- but it cannot unsay what the shell recorded. An input
    with ``env=`` reaches the environment, which is not world-readable the same
    way; one with a prompt reaches a terminal that does not echo. The finding
    asks for one of those, and it is a finding rather than a refusal because
    an existing app must keep working.
    """

    name = "secret-on-the-command-line"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding for every secret input with neither ``env=`` nor ``prompt=``."""
        if not is_command(shape):
            return
        for item in shape.inputs:
            if not item.secret or item.env is not None or item.prompt:
                continue
            yield at.finding(
                shape,
                self.name,
                f"input {item.what} is a secret with no env= and no prompt: typing it leaves it in ps and the "
                'shell history; give it Option(env="...") so it can arrive from the environment',
                line=_line(shape, at.arg_line(item.name)),
            )


class RequiredUntyped(CommandRule):
    """A required argument that is untyped is never checked."""

    name = "required-untyped"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding for every required positional input whose type is ``Any``."""
        if not is_command(shape):
            return
        for item in shape.inputs:
            if item.required and item.positional and type_name(item.type) == "Any":
                yield at.finding(
                    shape,
                    self.name,
                    f"input {item.what} is required but untyped: nothing checks its value",
                    line=_line(shape, at.arg_line(item.name)),
                )


class UnreadableSource(CommandRule):
    """Source that does not parse cannot be read, by the linter or by anyone else."""

    name = "unreadable-source"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding when the source of the command does not parse."""
        source = at.source
        if not is_command(shape) or source is None or source.error is None:
            return
        line = None if source.line is None else source.line + (source.error.lineno or 1) - 1
        yield at.finding(shape, self.name, f"cannot parse its source: {source.error.msg}", line=line)


class HandlerSource(CommandRule):
    """What a command function's source must not do."""

    name = "source"

    def check(self, shape: Shape, at: LintAt) -> Iterator[Finding]:
        """A finding for every default and every call the source of the command's handler must not have."""
        source = at.source
        if not is_command(shape):
            return
        if source is None or source.module is None or source.line is None:
            return
        visitor = _Visitor(at, shape)
        if source.function is not None:
            for name, default in _defaults(source.function):
                if _mutable(default):
                    visitor.add(
                        default,
                        "mutable-default",
                        f"the default of {name} is one mutable object shared by every invocation: "
                        "use Option(default_factory=...) or Argument(default_factory=...)",
                    )
        visitor.visit(source.module)
        yield from visitor.findings


#: The calls a handler's source must not make: the dotted name, the rule it is reported under, and why.
FORBIDDEN_CALLS: dict[str, tuple[str, str]] = {
    "print": (
        "print",
        "print() writes to the process's stdout, which corrupts --json and MCP: return a value, or use ctx.output / ctx.console",
    ),
    "builtins.print": (
        "print",
        "print() writes to the process's stdout, which corrupts --json and MCP: return a value, or use ctx.output / ctx.console",
    ),
    "input": (
        "input",
        "input() prompts outside the host and ignores --no-input: use ctx.ask, or Option(prompt=...)/Argument(prompt=...)",
    ),
    "builtins.input": (
        "input",
        "input() prompts outside the host and ignores --no-input: use ctx.ask, or Option(prompt=...)/Argument(prompt=...)",
    ),
    "asyncio.run": (
        "asyncio-run",
        "a handler already runs on the engine's event loop: await the coroutine instead",
    ),
}


class _Visitor(ast.NodeVisitor):
    """What a command function's source must not do; each finding is recorded at the line it is on."""

    def __init__(self, at: LintAt, shape: Shape) -> None:
        self.at = at
        self.shape = shape
        self.findings: list[Finding] = []

    def add(self, node: Located, rule: str, message: str) -> None:
        """Record one finding at the line of ``node``."""
        source = self.at.source
        line = source.line_of(node) if source is not None else None
        self.findings.append(self.at.finding(self.shape, rule, message, line=line))

    def visit_Call(self, node: ast.Call) -> None:
        called = _dotted(node.func)
        forbidden = FORBIDDEN_CALLS.get(called) if called is not None else None
        if forbidden is not None:
            self.add(node, *forbidden)
        elif called in ("Field", "narthex.Field"):
            for keyword in node.keywords:
                if keyword.arg == "default" and _mutable(keyword.value):
                    self.add(
                        keyword.value,
                        "field-default",
                        "a mutable default is one object shared by every invocation: use default_factory",
                    )
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if _dotted(node) == "sys.argv":
            self.add(node, "sys-argv", "the engine owns the command line: declare what the command takes as inputs")
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None or _dotted(node.type) == "BaseException":
            self.add(
                node,
                "bare-except",
                "a bare except swallows the interrupt that stops a command: catch Exception, or re-raise",
            )
        self.generic_visit(node)


class _Root(Shape):
    """The root of a serialized app: all the linter knows of a document it reads."""

    kind = "app"

    def __init__(self, name: str) -> None:
        self.name = name


#: The name C001 is reported under: a manifest file that no longer matches the code.
STALE = "manifest-or-stale"

#: The rules the linter applies, in the order their findings are reported.
#: Every one of them is about a shape. ``STALE`` is not here: see ``stale_manifest``.
RULES = RuleSet(
    [
        RootName(),
        Documentation(),
        InputHelp(),
        FieldDeclaresNothing(),
        SecretOnTheCommandLine(),
        RequiredUntyped(),
        UnreadableSource(),
        HandlerSource(),
    ]
)

#: Framework-owned built-ins predate the explicit Option/Argument spelling.
#: They still receive every other rule, but their legacy Field declarations are
#: not mistakes made by the application being checked.
BUILTIN_RULES = RuleSet(rule for rule in RULES.rules if rule.name != FieldDeclaresNothing.name)


def stale_manifest(root: App[Any], *, base: Path | None = None) -> Finding | None:
    """Rule C001: the finding for a ``narthex.json`` under ``base`` that the code has moved past, or ``None``.

    This is deliberately not a member of ``RULES``. A rule there is asked
    about a *shape* -- a command, a group, an input -- and it is asked by
    ``lint(document)`` too, on a document that was read from somewhere other
    than a project and has no directory to look in. C001 needs a shape *and* a
    file next to it, so it is asked once, of the app, by the command that has a
    directory (``narthex_tools.cli.services.toolchain.Toolchain.check``). To put it in the
    set would be a rule whose ``applies`` is ``False`` for everything but a root
    that happens to carry a path -- a rule in name, a branch in fact.

    A project with no manifest has nothing stale: a manifest is written when it
    is asked for (``narthex manifest``) or by a build, not on every run, and a
    tool that has never been given one is not failing. An app that does not
    build gets no answer here either -- its declaration problems are reported,
    and comparing a manifest against a document that is only a name and a list
    of problems would report a second failure for one mistake.
    """
    if base is None:
        return None
    written = base / manifest.MANIFEST
    if not written.is_file():
        return None
    try:
        root.tree()
    except StartupError:
        return None
    stale = manifest.difference(written.read_text(encoding="utf-8"), root.document(base=base))
    if stale is None:
        return None
    return Finding(STALE, f"the manifest has gone stale: {stale}", (root.name,), manifest.MANIFEST, None)


def lint_app(root: App[Any], *, base: Path | None = None) -> Report:
    """Every finding in what an app declares: its documentation, its inputs, the source of its handlers.

    An app that does not build is reported the way the engine reports it: its
    declaration problems, as findings.
    """
    report = Report(app=root.name)
    try:
        root.tree()
    except StartupError as exc:
        report.findings.extend(_problem(problem, (root.name,)) for problem in exc.problems)
        return report
    _lint_group(root, LintAt((root.name,), base), report)
    return report


def lint(document: Mapping[str, Any]) -> Report:
    """Every finding in a current v1 serialized app: its problems first, then each command."""
    version(document)
    name = text(document.get("name")) or ""
    report = Report(app=name)
    for item in listed(document.get("problems")):
        if instance_of(item, dict):
            report.findings.append(_problem(Problem.from_ir(cast("dict[str, Any]", item)), (name,)))
    report.findings.extend(RULES.check(_Root(name), LintAt((name,))))
    for path, descriptor in walk(document, (name,)):
        report.commands += 1
        report.params += len(listed(descriptor.get("params")))
        report.findings.extend(lint_command(descriptor, path))
    return report


def lint_command(descriptor: Mapping[str, Any], path: tuple[str, ...]) -> list[Finding]:
    """What is wrong with one serialized command: its documentation, its inputs, and what its source does."""
    return RULES.check(SerializedCommand(descriptor), LintAt(path))


def _lint_group(group: CommandGroup[Any], at: LintAt, report: Report, *, builtin: bool = False) -> None:
    """Ask one group and everything declared under it."""
    rules = BUILTIN_RULES if builtin else RULES
    report.findings.extend(group.lint(rules, at))
    declared = group.declarations
    for command in (declared.own, *declared.commands):
        if command is None:
            continue
        report.commands += 1
        report.params += len(command.inputs)
        report.findings.extend(command.lint(rules, at if command is declared.own else at.under(command.name)))
    for hook in declared.hooks:
        report.findings.extend(hook.lint(rules, at))
    for renderer in declared.renderers:
        report.findings.extend(renderer.lint(rules, at))
    for mount in declared.mounts:
        _lint_group(mount.group, at.under(mount.name), report, builtin=builtin or mount.builtin)


def _problem(problem: Problem, path: tuple[str, ...]) -> Finding:
    """A declaration problem, as the linter reports it."""
    return Finding("problem", problem.message, problem.path or path, problem.file, problem.line)


def _line(shape: Shape, found: int | None) -> int | None:
    """The line a finding is reported at: where it was found, else the line the function starts on."""
    if found is not None:
        return found
    facts = shape.facts
    return facts.line if facts is not None else None


def _defaults(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[tuple[str, ast.expr]]:
    """Every parameter that has a default, with it."""
    args = function.args
    positional = [*args.posonlyargs, *args.args]
    for arg, default in zip(positional[len(positional) - len(args.defaults) :], args.defaults, strict=True):
        yield arg.arg, default
    for arg, maybe in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        if maybe is not None:
            yield arg.arg, maybe


def _dotted(node: ast.expr) -> str | None:
    """The dotted name of an expression: ``print``, ``asyncio.run``, ``sys.argv``; ``None`` for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted(node.value)
        return f"{parent}.{node.attr}" if parent is not None else None
    return None


def _mutable(node: ast.expr) -> bool:
    """True for a default that is one object every invocation shares: a list, dict or set, or a call that makes one."""
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    return isinstance(node, ast.Call) and _dotted(node.func) in ("list", "dict", "set")
