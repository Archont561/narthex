"""The manifest: the IR of an app as one file, and the drift check over it.

The manifest is not a second format. It is ``App.document`` written to disk,
with the keys in the order the document builds them, so a run, a commit and a
second implementation can all be compared byte for byte. The same bytes are what
a second engine or a generated client reads instead of importing the app, and
``narthex check`` reports a manifest that no longer matches the code as an error.

The file is ``narthex.json`` at the root of the project, which is the directory
``--path`` names: the same directory the app is imported from, so the manifest
travels with the source and the drift check has one answer to give.
"""

from __future__ import annotations

import json
from typing import Any

#: The file a manifest is written to, under the directory the app is loaded from.
MANIFEST = "narthex.json"


def write_manifest(document: dict[str, Any]) -> str:
    """The manifest text for ``document``: two-space JSON, keys in the document's own order, one final newline.

    The order is not sorted: the serializer builds every descriptor in a fixed
    order, and that order is what a human reading a diff can follow. Sorting
    would make the file stable for the same ``json.dumps`` call, but it would no
    longer say what the IR says (§9.9 of doc-19: the manifest is the IR).
    """
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def difference(written: str, document: dict[str, Any]) -> str | None:
    """What is stale between a manifest's text and the document the code builds; ``None`` when nothing is.

    The comparison is over the text, because that is what a consumer reads and
    what a build hashes. A document that differs only in key order or indentation
    is still stale: the manifest is the IR, and two spellings of it are two facts.

    The answer names the first line that differs, with the line number in the
    file, so a reader can open the file at the line that moved. A file that is
    not JSON at all says so.
    """
    current = write_manifest(document)
    if written == current:
        return None
    try:
        json.loads(written)
    except ValueError as exc:
        return f"the manifest is not JSON: {exc}"
    old, new = written.splitlines(), current.splitlines()
    for number, (was, now) in enumerate(zip(old, new, strict=False), start=1):
        if was != now:
            return f"line {number} was {was.strip()!r}, the code says {now.strip()!r}"
    longer, what = (new, "missing") if len(new) > len(old) else (old, "extra")
    number = min(len(old), len(new)) + 1
    return f"line {number} is {what} in the manifest: {longer[-1].strip()!r}"
