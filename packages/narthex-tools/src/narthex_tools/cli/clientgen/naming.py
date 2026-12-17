"""Portable, collision-free identifiers for generated clients.

A manifest names commands and JSON properties, not Python, TypeScript, or Rust
identifiers. Keep the original names for the command line and JSON wire format;
normalize only the symbols the generated source has to declare.
"""

from __future__ import annotations

import keyword
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

_TYPESCRIPT_KEYWORDS = frozenset(
    [
        "abstract",
        "any",
        "as",
        "asserts",
        "bigint",
        "boolean",
        "break",
        "case",
        "catch",
        "class",
        "const",
        "constructor",
        "continue",
        "debugger",
        "declare",
        "default",
        "delete",
        "do",
        "else",
        "enum",
        "eval",
        "export",
        "extends",
        "false",
        "finally",
        "for",
        "from",
        "function",
        "get",
        "if",
        "implements",
        "import",
        "in",
        "infer",
        "instanceof",
        "interface",
        "is",
        "keyof",
        "let",
        "module",
        "namespace",
        "never",
        "new",
        "null",
        "number",
        "object",
        "package",
        "arguments",
        "private",
        "protected",
        "public",
        "readonly",
        "require",
        "global",
        "return",
        "set",
        "static",
        "string",
        "super",
        "switch",
        "symbol",
        "this",
        "throw",
        "true",
        "try",
        "type",
        "typeof",
        "undefined",
        "unique",
        "unknown",
        "var",
        "void",
        "while",
        "with",
        "yield",
        "async",
        "await",
        "override",
        "satisfies",
        "using",
    ]
)

_RUST_KEYWORDS = frozenset(
    [
        "as",
        "async",
        "await",
        "break",
        "const",
        "continue",
        "crate",
        "dyn",
        "else",
        "enum",
        "extern",
        "false",
        "fn",
        "for",
        "gen",
        "if",
        "impl",
        "in",
        "let",
        "loop",
        "match",
        "mod",
        "move",
        "mut",
        "pub",
        "ref",
        "return",
        "self",
        "Self",
        "static",
        "struct",
        "super",
        "trait",
        "true",
        "type",
        "unsafe",
        "use",
        "where",
        "while",
        "abstract",
        "become",
        "box",
        "do",
        "final",
        "macro",
        "override",
        "priv",
        "typeof",
        "unsized",
        "virtual",
        "yield",
        "try",
        "union",
    ]
)


def _keywords(target: str) -> frozenset[str]:
    """Keywords that cannot be emitted as a bare identifier in ``target``."""
    if target == "python":
        return frozenset(keyword.kwlist)
    if target == "typescript":
        return _TYPESCRIPT_KEYWORDS
    if target == "rust":
        return _RUST_KEYWORDS
    raise ValueError(f"unknown identifier target {target!r}")


def safe_identifier(
    value: str,
    target: str,
    *,
    fallback: str = "value",
    normalize: Callable[[str], str] | None = None,
) -> str:
    """Return a syntactically valid identifier in ``target``.

    This does not promise uniqueness; use ``allocate_identifiers`` when a
    collection of source names must remain distinct after normalization.
    """
    base = normalize(value) if normalize is not None else value
    allowed = r"[^A-Za-z0-9_$]" if target == "typescript" else r"[^A-Za-z0-9_]"
    base = re.sub(allowed, "_", base)
    if not base or (target == "rust" and base == "_"):
        base = fallback
    if base[0].isdigit():
        base = "_" + base
    if base in _keywords(target):
        base += "_"
    return base


def allocate_identifiers(
    values: Iterable[str],
    target: str,
    *,
    reserved: Iterable[str] = (),
    fallback: str = "value",
    normalize: Callable[[str], str] | None = None,
    collision_separator: str = "_",
) -> list[str]:
    """Normalize names in order, suffixing collisions without changing the inputs.

    ``reserved`` contains other symbols in the same namespace. Normal names are
    left alone so adding this safeguard does not churn the generated API.
    """
    used = set(reserved)
    result: list[str] = []
    for value in values:
        base = safe_identifier(value, target, fallback=fallback, normalize=normalize)
        name = base
        suffix = 2
        while name in used:
            name = f"{base}{collision_separator}{suffix}"
            suffix += 1
        used.add(name)
        result.append(name)
    return result
