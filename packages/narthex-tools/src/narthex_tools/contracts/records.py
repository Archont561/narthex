"""Framework-independent records shared by the tools layers.

The contracts package is the bottom of the internal dependency graph.  It owns
plain data and small structural helpers, not Narthex objects or project models.
"""

from __future__ import annotations

import ast
import inspect
import re
import textwrap
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping


class ToolError(Exception):
    """An error raised by a framework-independent adapter.

    Providers translate this to the public framework error at the CLI edge.
    """

    kind = "internal"
    exit_code = 1

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint


class ToolConflict(ToolError):
    """The current state does not allow an operation."""

    kind = "conflict"
    exit_code = 5


_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


def valid_name(name: str) -> bool:
    """Whether ``name`` is a valid command or project name."""
    return _NAME.match(name) is not None


def relative(file: str | None, base: Path | None) -> str | None:
    """Make a source file path relative to ``base`` when possible."""
    if file is None or base is None:
        return file
    try:
        return str(Path(file).resolve().relative_to(base.resolve()))
    except ValueError:
        return file


@dataclass(frozen=True)
class Problem:
    """One invalid declaration, independent of the framework that declared it."""

    message: str
    path: tuple[str, ...] = ()
    file: str | None = None
    line: int | None = None

    @property
    def where(self) -> str:
        """Return the command path associated with this record."""
        return " ".join(self.path)

    @property
    def location(self) -> str | None:
        """Return the source location associated with this record."""
        if self.file is None or self.line is None:
            return None
        return f"{self.file}:{self.line}"

    def at(self, path: tuple[str, ...]) -> Problem:
        """Narrow this location to a child command path."""
        return replace(self, path=path)

    def under(self, path: tuple[str, ...]) -> Problem:
        """Narrow this location below a command name."""
        return replace(self, path=(*path, *self.path))

    def to_ir(self, *, base: Path | None = None) -> dict[str, Any]:
        """Convert this record to its IR representation."""
        out: dict[str, Any] = {"kind": "problem", "path": list(self.path), "message": self.message}
        file = relative(self.file, base)
        if file is not None:
            out["file"] = file
        if self.line is not None:
            out["line"] = self.line
        return out

    @classmethod
    def from_ir(cls, data: dict[str, Any]) -> Problem:
        """Build this record from its IR representation."""
        path = data.get("path")
        parts = path if isinstance(path, list) else []
        line = data.get("line")
        return cls(
            str(data.get("message", "")),
            tuple(str(part) for part in parts),
            data.get("file") if isinstance(data.get("file"), str) else None,
            line if isinstance(line, int) and not isinstance(line, bool) else None,
        )

    def __str__(self) -> str:
        return f"{self.where}: {self.message}" if self.path else self.message


@dataclass(frozen=True)
class Finding:
    """One lint finding with a stable, JSON-serializable location."""

    rule: str
    message: str
    path: tuple[str, ...] = ()
    file: str | None = None
    line: int | None = None

    @property
    def where(self) -> str:
        """Return the command path associated with this record."""
        return " ".join(self.path) or "(root)"

    @property
    def location(self) -> str | None:
        """Return the source location associated with this record."""
        if self.file is None or self.line is None:
            return None
        return f"{self.file}:{self.line}"


class Facts:
    """The source facts of a declaration, read lazily like the runtime facts."""

    def __init__(
        self,
        fn: Any = None,
        *,
        module: str | None = None,
        qualname: str | None = None,
        file: str | None = None,
        line: int | None = None,
        source: str | None = None,
    ) -> None:
        self.fn = fn
        self.module = module if module is not None else getattr(fn, "__module__", None)
        self.qualname = qualname if qualname is not None else getattr(fn, "__qualname__", None)
        self._located: tuple[str | None, int | None, str | None] | None = None
        if fn is None:
            self._located = (file, line, source)

    @property
    def _where(self) -> tuple[str | None, int | None, str | None]:
        if self._located is None:
            self._located = _locate(self.fn)
        return self._located

    @property
    def file(self) -> str | None:
        """Return the source file, if one is available."""
        return self._where[0]

    @property
    def line(self) -> int | None:
        """Return the source line, if one is available."""
        return self._where[1]

    @property
    def source(self) -> str | None:
        """Return the source text, if one is available."""
        return self._where[2]


def _locate(fn: Any) -> tuple[str | None, int | None, str | None]:
    try:
        file = inspect.getsourcefile(fn)
    except TypeError:
        return None, None, None
    try:
        lines, start = inspect.getsourcelines(fn)
    except (OSError, TypeError):
        code = getattr(fn, "__code__", None)
        return file, getattr(code, "co_firstlineno", None), None
    return file, start, textwrap.dedent("".join(lines))


def _function_of(module: ast.Module) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    found: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for item in module.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found = item
    return found


@dataclass(frozen=True)
class Source:
    """Parsed source of one declaration, including syntax errors."""

    text: str
    module: ast.Module | None
    error: SyntaxError | None
    function: ast.FunctionDef | ast.AsyncFunctionDef | None
    line: int | None

    @classmethod
    def of(cls, facts: Any) -> Source | None:
        """Build a source record from declaration facts."""
        text = facts.source
        if not text or not text.strip():
            return None
        try:
            module = ast.parse(text)
        except SyntaxError as exc:
            return cls(text, None, exc, None, facts.line)
        return cls(text, module, None, _function_of(module), facts.line)

    def line_of(self, node: ast.AST) -> int | None:
        """Return the declaration's source line."""
        lineno = getattr(node, "lineno", None)
        return None if self.line is None or lineno is None else self.line + lineno - 1

    def arg_line(self, name: str) -> int | None:
        """Return the source line for an argument."""
        if self.function is None:
            return None
        function = self.function
        args = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
        for arg in args:
            if arg.arg == name:
                return self.line_of(arg)
        return None


@dataclass(frozen=True)
class LintAt:
    """Where a shape is being linted."""

    path: tuple[str, ...] = ()
    base: Path | None = None
    source: Source | None = None

    def under(self, name: str) -> LintAt:
        """Narrow this location below a command name."""
        return LintAt((*self.path, name), self.base)

    def in_function(self, source: Source | None) -> LintAt:
        """Narrow this location to a function."""
        return replace(self, source=source)

    def arg_line(self, name: str) -> int | None:
        """Return the source line for an argument."""
        if self.source is None:
            return None
        found = self.source.arg_line(name)
        return found if found is not None else self.source.line

    def finding(self, shape: Any, rule: str, message: str, *, line: int | None = None) -> Finding:
        """Create a finding at this location."""
        facts = shape.facts
        return Finding(rule, message, self.path, relative(facts.file, self.base) if facts is not None else None, line)


@dataclass(frozen=True)
class Input:
    """The input fields read by the pure lint rules."""

    name: str
    type: Any = None
    positional: bool = False
    required: bool = False
    default: Any = None
    flag: str | None = None
    help: str | None = None
    prompt: str | None = None
    secret: bool = False
    env: str | None = None
    declared: str = "plain"

    @property
    def what(self) -> str:
        """Return a human-readable description."""
        return self.flag or f"<{self.name}>"


class SerializedCommand:
    """A command read from an IR descriptor, without importing a declaration runtime."""

    kind = "command"

    def __init__(self, descriptor: Mapping[str, Any]) -> None:
        self.descriptor = descriptor
        self.name = str(descriptor.get("name", ""))
        self.summary = descriptor.get("summary") if isinstance(descriptor.get("summary"), str) else ""
        self.description = descriptor.get("description") if isinstance(descriptor.get("description"), str) else ""
        self.facts = Facts(
            None,
            module=descriptor.get("module") if isinstance(descriptor.get("module"), str) else None,
            qualname=descriptor.get("qualname") if isinstance(descriptor.get("qualname"), str) else None,
            file=descriptor.get("file") if isinstance(descriptor.get("file"), str) else None,
            line=descriptor.get("line") if isinstance(descriptor.get("line"), int) and not isinstance(descriptor.get("line"), bool) else None,
            source=descriptor.get("source") if isinstance(descriptor.get("source"), str) else None,
        )
        self.inputs = tuple(
            Input(
                name=str(item.get("name", "")),
                type=item.get("type"),
                positional=bool(item.get("positional")),
                required=bool(item.get("required")),
                default=item.get("default"),
                flag=item.get("flag") if isinstance(item.get("flag"), str) else None,
                help=item.get("help") if isinstance(item.get("help"), str) else None,
                prompt=item.get("prompt") if isinstance(item.get("prompt"), str) else None,
                secret=bool(item.get("secret")),
                env=item.get("env") if isinstance(item.get("env"), str) else None,
                declared=str(item.get("declared", "plain")),
            )
            for item in descriptor.get("params", [])
            if isinstance(item, dict)
        )


@dataclass(frozen=True)
class GeneratedFile:
    """A generated file and its overwrite/staleness declaration."""

    path: str
    template: str
    overwrite: str = "protect"
    content: str | None = None
    sha256: str | None = None
    required: bool = True


@dataclass
class Report:
    """The result of linting an application."""

    app: str
    commands: int = 0
    params: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Return whether this record is valid."""
        return not self.findings


@dataclass(frozen=True)
class NewTool:
    """A planned scaffold and its generated-file hashes."""

    name: str
    package: str
    directory: str
    root: Path
    files: dict[str, str]
    generated: dict[str, GeneratedFile] = field(default_factory=dict)
    force: bool = False

    @property
    def existing(self) -> list[str]:
        """Return existing files relative to the planned root."""
        return [relative for relative in self.files if (self.root / relative).exists()]

    def with_force(self, force: bool) -> NewTool:
        """Return the plan with an explicit overwrite choice."""
        return replace(self, force=force)


@dataclass(frozen=True)
class NewCommand:
    """One command module planned by ``narthex add``."""

    path: str
    function: str
    root: Path
    relative: Path
    text: str

    @property
    def exists(self) -> bool:
        """Return whether the planned file exists."""
        return (self.root / self.relative).exists()


def finding_record(finding: Finding) -> dict[str, Any]:
    """Convert one finding to the stable JSON record used by the CLI."""
    return {
        "rule": finding.rule,
        "path": list(finding.path),
        "where": finding.where,
        "location": finding.location,
        "message": finding.message,
    }


def report_record(report: Report) -> dict[str, Any]:
    """Convert a report to the JSON record used by the CLI."""
    return {
        "app": report.app,
        "ok": report.ok,
        "commands": report.commands,
        "params": report.params,
        "findings": [finding_record(item) for item in report.findings],
    }


__all__ = [
    "Facts",
    "Finding",
    "GeneratedFile",
    "Input",
    "LintAt",
    "NewCommand",
    "NewTool",
    "Problem",
    "Report",
    "SerializedCommand",
    "Source",
    "ToolConflict",
    "ToolError",
    "finding_record",
    "relative",
    "report_record",
    "valid_name",
]
