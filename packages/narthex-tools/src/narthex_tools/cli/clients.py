"""Typed clients for an app, generated from its manifest -- the public names.

The generator itself is ``narthex_tools.cli.clientgen``: one module for reading a
manifest, one for turning a manifest into a type, and one per target language, so
that a change to the Rust client is a change to one file. This module is the name
the rest of the package imports, and it re-exports what a caller needs rather than
making every caller know the layout.

    >>> from narthex_tools.cli.clients import generate, EMITTERS

The contract is the *command line*: a command path plus its arguments. The generated
client builds argv, runs the binary, and decodes its `--json` output, so the client
has no runtime dependency on narthex at all.

Return types are typed when the manifest describes them. Primitive and container
results can be inferred from the command's return annotation; `$defs` resolves model
references such as `Invoice` into `Promise<Invoice>` in TypeScript and a struct in
Rust. An unresolved model in a manifest without `$defs` stays open (`Any`/`unknown`/
`String`): emitting `interface Invoice {}` for a model whose fields are unknown
would typecheck and then lie to every caller.
"""

from __future__ import annotations

from narthex_tools.cli.clientgen import EMITTERS, FILENAMES, Generated, generate

__all__ = ["EMITTERS", "FILENAMES", "Generated", "generate"]
