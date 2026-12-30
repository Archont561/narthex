"""Typed clients for an app, generated from its manifest.

One input (the document), several emitters, and every emitter a deterministic
function from the document to text -- the shape hey-api uses, for the same reason:
a generator that cannot reach the app can run anywhere a manifest exists, and its
output can be diffed. The per-language templates render command methods and types;
each emitter keeps its own invocation and error-handling runtime.

The contract is the *command line*: a command path plus its arguments. A generated
client therefore builds argv, runs the binary, decodes stdout as JSON. That is the
only interface narthex has.

=================  =========================================================
manifest.py        the document, read: commands, inputs, return types
schema.py          a manifest input or a JSON Schema, as a type in a target
python_.py         Python model and method context, plus its invocation runtime
typescript.py      TypeScript model and method context, plus its invocation runtime
rust.py            Rust model and method context, plus its invocation runtime
template.py        the lazy bridge to the shared Jinja environment
templates/         one Jinja template per language for methods and types
=================  =========================================================

``EMITTERS`` holds the three, ``FILENAMES`` the file each is written to, and
``generate`` is the entry point the command calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from narthex_tools.adapters.clientgen.python_ import python_client
from narthex_tools.adapters.clientgen.rust import rust_client
from narthex_tools.adapters.clientgen.typescript import typescript_client
from narthex_tools.services.ir import version as ir_version

__all__ = ["EMITTERS", "FILENAMES", "Generated", "generate"]

EMITTERS = {"python": python_client, "typescript": typescript_client, "rust": rust_client}

#: The file each target is written to.
FILENAMES = {"python": "client.py", "typescript": "client.ts", "rust": "client.rs"}


@dataclass
class Generated:
    """One generated file."""

    target: str
    filename: str
    text: str = ""
    extra: dict[str, str] = field(default_factory=dict)


def generate(document: dict[str, Any], target: str, *, defs: dict[str, Any] | None = None) -> Generated:
    """Generate one client from a manifest document.

    `defs` is the manifest's `$defs`, which resolves named model results. Primitive
    and container results can be inferred from their return annotations without it;
    an unresolved model remains open when its schema is not present.
    """
    if target not in EMITTERS:
        raise ValueError(f"unknown target {target!r}; choose from {sorted(EMITTERS)}")
    ir_version(document)
    return Generated(target=target, filename=FILENAMES[target], text=EMITTERS[target](document, defs))
