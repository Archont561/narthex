"""The tree of an app, read three ways: ``narthex routes``, ``narthex deps`` and ``narthex explain``'s vocabulary.

All three work from the serialized document rather than from a live ``App``,
because that is what the IR is for: one record per command, with its inputs, its
dependencies and the file it came from. ``walk_unchecked`` supplies the shared
shape traversal; the caller owns version validation. Nothing imports the app it describes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from narthex.core.serialize import walk_unchecked as walk

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


def route_records(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One record per command: its path, the flags it takes, its inputs, and where it is defined.

    A flag is written as it is typed, ``--name``, and a positional as ``<name>``,
    so one column answers "how do I call it" for both. The HTTP half of a route
    would be doc-14's; a command line has one address, which is its words.
    """
    records: list[dict[str, Any]] = []
    root = str(document.get("name", "app"))
    for path, descriptor in walk(document, (root,)):
        flags: list[str] = []
        for param in descriptor.get("params", ()):
            if param["positional"]:
                flags.append(f"<{param['name']}>")
            elif param["type"] == "bool":
                flags.append(str(param["flag"]))
            else:
                flags.append(f"{param['flag']} <{param['name']}>")
        records.append(
            {
                "path": list(path),
                "command": " ".join(path[1:]) or "",
                "flags": flags,
                "summary": descriptor.get("summary") or "",
                "module": descriptor.get("module", ""),
                "file": descriptor.get("file", ""),
                "line": descriptor.get("line", 0),
                "has_http": False,
            }
        )
    return records


def dependency_records(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One record per (command, dependency) pair: what is asked for, by whom, and whether it is cached.

    ``use_cache`` is per declaration, so the same provider may be cached for one
    command and fresh for another; the record keeps the command, because that is
    the scope a request lives in.
    """
    records: list[dict[str, Any]] = []
    root = str(document.get("name", "app"))
    for path, descriptor in walk(document, (root,)):
        for item in descriptor.get("depends", ()):
            records.append(
                {
                    "command": " ".join(path[1:]) or root,
                    "name": item["name"],
                    "module": item.get("module", ""),
                    "returns": (item.get("returns") or {}).get("type") or "Any",
                    "cached": bool(item.get("use_cache", True)),
                    "file": item.get("file", ""),
                    "line": item.get("line", 0),
                }
            )
    return records


def explain_record(document: Mapping[str, Any], path: Sequence[str], *, args: str | None, values: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """What a run of ``path`` would do: the command it reaches, what it needs, and what it would receive.

    ``values`` are the inputs the resolver already converted -- ``None`` when the
    line was only looked at, which is what ``--dry`` means. Nothing is called:
    the record is the answer, and calling it is what ``narthex run`` does.
    """
    descriptor = next((item for word, item in walk(document, (str(document.get("name", "app")),)) if word == tuple(path)), None)
    if descriptor is None:
        raise KeyError(" ".join(path))
    record: dict[str, Any] = {
        "path": list(path),
        "summary": descriptor.get("summary") or "",
        "inputs": [
            {
                "name": param["name"],
                "flag": None if param["positional"] else param["flag"],
                "type": param["type"],
                "required": param["required"],
                "default": param.get("default"),
            }
            for param in descriptor.get("params", ())
        ],
        "depends": [item["name"] for item in descriptor.get("depends", ())],
        "called": values is not None,
        "args": args,
    }
    if values is not None:
        record["values"] = {name: _shown(value) for name, value in values.items()}
    return record


def _shown(value: Any) -> Any:
    """A resolved value as a record holds it: a secret stays a name, never a value."""
    from narthex.core.secret import Secret

    if isinstance(value, Secret):
        return "<redacted>"
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)
