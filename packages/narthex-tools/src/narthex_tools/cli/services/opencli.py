"""The OpenCLI Specification document of an app, projected from its IR.

The OCS (``opencli.org``) is the closest thing to OpenAPI for a command line:
``opencli`` version, ``info``, and one root ``command`` with nested ``commands``,
``options``, ``arguments`` and ``exitCodes``. This module is the projection --
read the tree the IR already builds, emit that shape, change nothing about the
IR itself.

The projection is explicitly lossy (decision-22): the OCS has no field for
hooks, renderers, dependencies, returns or settings, and no type field at all,
so ``int``, ``bool`` and ``float`` survive only in ``metadata``, which the spec
added for extension. What survives is the shape of the command line: the words,
the inputs, the help, and the nesting.

The module reads a mapping and imports nothing of the app -- the boundary the
client generator keeps. The version is a parameter for the same reason: the
document is built from the IR the caller hands over, in a process that may
never have imported the app.

Two findings the working spike left behind, written around here:

- A mounted ``CommandGroup`` is in the IR's ``apps``, not ``commands``.
  Reading only ``commands`` drops an entire sub-tree -- and the document still
  validates, which is why the golden pins a nested group.
- ``arity.maximum`` cannot be ``null``: the published schema rejects it even
  though the prose says an absent maximum means unlimited. The key is omitted.

The two pins below are the point of the task: upstream calls the specification
a proposal, so the version this projection speaks and the schema that checks
it are constants here, edited deliberately -- not values that arrive inside a
golden diff.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

#: The OCS version this projection emits, as the document's ``opencli`` field.
OPENCLI = "0.1"

#: The schema that validates what this module writes. Vendored under
#: ``tests/fixtures`` so a test never needs the network to check the pin.
SCHEMA_URL = "https://raw.githubusercontent.com/spectreconsole/open-cli/main/schema.json"


def write(document: Mapping[str, Any]) -> str:
    """The document as text: two-space JSON, keys in the order they are built, one final newline.

    The byte style of ``services.manifest.write_manifest``, for its reason: a
    diff follows the document, not the alphabet.
    """
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def document(ir: Mapping[str, Any], *, version: str) -> dict[str, Any]:
    """The OpenCLI Description of the IR document ``ir``.

    ``version`` is the application version the required ``info.version`` field
    carries; the IR records no version of an app, so the caller states one.
    """
    name = str(ir.get("name", "app"))
    info: dict[str, Any] = {"title": name, "version": version}
    if help_text := ir.get("help"):
        info["summary"] = help_text
    return {"$schema": SCHEMA_URL, "opencli": OPENCLI, "command": _node(name, ir), "info": info}


def _node(name: str, node: Mapping[str, Any]) -> dict[str, Any]:
    """One IR node as a Command Object: its own command's inputs, then its children.

    ``commands`` holds the mounted command wrappers and ``apps`` the mounted
    groups; both become nested commands, which is the whole of the tree walk.
    """
    command: dict[str, Any] = {"name": name}
    if help_text := node.get("help"):
        command["description"] = help_text
    own = node.get("command")
    if isinstance(own, Mapping):
        _inputs(own.get("params") or (), command)
    children = [_wrapper(child) for child in node.get("commands", ())] + [_node(str(child["name"]), child) for child in node.get("apps", ())]
    if children:
        command["commands"] = children
    return command


def _wrapper(wrapper: Mapping[str, Any]) -> dict[str, Any]:
    """One mounted command: the word the user types, not the function's own name."""
    descriptor = wrapper.get("command") or {}
    command: dict[str, Any] = {"name": str(wrapper.get("name", ""))}
    prose = "\n\n".join(text for text in (descriptor.get("summary"), descriptor.get("description")) if text)
    if prose:
        command["description"] = prose
    if descriptor.get("builtin"):
        command["hidden"] = True
    _inputs(descriptor.get("params") or (), command)
    return command


def _inputs(params: Sequence[Mapping[str, Any]], command: dict[str, Any]) -> None:
    """The inputs of one command: flags by their spelling, positionals in their order."""
    options = [_option(param) for param in params if not param.get("positional")]
    arguments = [_argument(param) for param in params if param.get("positional")]
    if options:
        command["options"] = options
    if arguments:
        command["arguments"] = arguments


def _option(param: Mapping[str, Any]) -> dict[str, Any]:
    """One flag: its spelling, whether it must be given, the value it takes, and the type the OCS has no field for."""
    option: dict[str, Any] = {"name": str(param.get("flag") or f"--{str(param.get('name', '')).replace('_', '-')}")}
    if param.get("required"):
        option["required"] = True
    if help_text := param.get("help"):
        option["description"] = help_text
    kind = param.get("type")
    metadata: list[dict[str, Any]] = [{"name": "x-narthex-type", "value": kind}] if kind else []
    if (default := param.get("default")) is not None:
        metadata.append({"name": "x-narthex-default", "value": default})
    if metadata:
        option["metadata"] = metadata
    if kind == "bool":
        return option  # a switch: it takes no value, the way `--dry-run` takes none
    value: dict[str, Any] = {"name": str(param.get("name", "value")), "required": True}
    value["arity"] = {"minimum": 1} if _variadic(kind) else {"minimum": 1, "maximum": 1}
    if choices := param.get("choices"):
        value["acceptedValues"] = [str(choice) for choice in choices]
    option["arguments"] = [value]
    return option


def _argument(param: Mapping[str, Any]) -> dict[str, Any]:
    """One positional: its word, whether it must be given, and how many times it may appear."""
    argument: dict[str, Any] = {"name": str(param.get("name", "argument"))}
    if param.get("required"):
        argument["required"] = True
    kind = param.get("type") or ""
    # A variadic argument spells its minimum and leaves the maximum out: the
    # published schema rejects `maximum: null` though the prose means unlimited.
    argument["arity"] = (
        {"minimum": 1 if param.get("required") else 0}
        if _variadic(kind)
        else {
            "minimum": 1 if param.get("required") else 0,
            "maximum": 1,
        }
    )
    if choices := param.get("choices"):
        argument["acceptedValues"] = [str(choice) for choice in choices]
    kind_metadata = [{"name": "x-narthex-type", "value": kind}] if kind else []
    if (default := param.get("default")) is not None:
        kind_metadata.append({"name": "x-narthex-default", "value": default})
    if kind_metadata:
        argument["metadata"] = kind_metadata
    return argument


def _variadic(kind: str | None) -> bool:
    """Whether the annotation takes more than one value: a sequence, spelled the way the IR spells it."""
    return bool(kind) and kind.startswith(("list[", "Sequence[", "tuple[", "set["))
