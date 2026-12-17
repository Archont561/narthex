"""Where a declared function is: its facts, and its source parsed once.

The file of a function is read when it is first asked for, so declaring a
command costs nothing.
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Callable


def relative(file: str | None, base: Path | None) -> str | None:
    """``file`` relative to ``base`` when it is under it, else as it is."""
    if file is None or base is None:
        return file
    try:
        return str(Path(file).resolve().relative_to(base.resolve()))
    except ValueError:
        return file


class Facts:
    """What a declared function is and where it is: its module, qualified name, file, first line and source.

    The file is read when it is first asked for, so declaring a command costs nothing.
    """

    def __init__(
        self,
        fn: Callable[..., Any] | None = None,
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
            self._located = _locate(cast("Callable[..., Any]", self.fn))
        return self._located

    @property
    def file(self) -> str | None:
        """The file the function is declared in."""
        return self._where[0]

    @property
    def line(self) -> int | None:
        """The line its source starts on."""
        return self._where[1]

    @property
    def source(self) -> str | None:
        """Its source, dedented; ``None`` when it cannot be read."""
        return self._where[2]

    def to_ir(self, *, base: Path | None = None, source: bool = False) -> dict[str, Any]:
        """The facts as IR fields; ``source`` adds the source itself."""
        facts: dict[str, Any] = {"module": self.module, "qualname": self.qualname}
        file, line, text = self._where
        if file is not None:
            facts["file"] = relative(file, base)
        if line is not None:
            facts["line"] = line
        if source and text is not None:
            facts["source"] = text
        return facts


def _locate(fn: Callable[..., Any]) -> tuple[str | None, int | None, str | None]:
    """The file, the first line and the source of ``fn``; ``None`` for whatever cannot be read."""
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


def arguments(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    """Every parameter a parsed function declares."""
    return [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]


def function_of(module: ast.Module) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    """The function a parsed source is of: the last one declared at its top level."""
    found: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for item in module.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found = item
    return found


@dataclass(frozen=True)
class Source:
    """The source of one declared function, parsed once."""

    text: str
    module: ast.Module | None
    error: SyntaxError | None
    function: ast.FunctionDef | ast.AsyncFunctionDef | None
    line: int | None

    @classmethod
    def of(cls, facts: Facts) -> Source | None:
        """The parsed source of ``facts``; ``None`` when there is none to parse."""
        text = facts.source
        if not text or not text.strip():
            return None
        try:
            module = ast.parse(text)
        except SyntaxError as exc:
            return cls(text, None, exc, None, facts.line)
        return cls(text, module, None, function_of(module), facts.line)

    def line_of(self, node: ast.AST) -> int | None:
        """The line of ``node`` in the file; ``None`` when the line of the source is not known."""
        lineno = getattr(node, "lineno", None)
        return None if self.line is None or lineno is None else self.line + lineno - 1

    def arg_line(self, name: str) -> int | None:
        """The line the parameter ``name`` is declared on; ``None`` when it is not found."""
        if self.function is None:
            return None
        for arg in arguments(self.function):
            if arg.arg == name:
                return self.line_of(arg)
        return None
